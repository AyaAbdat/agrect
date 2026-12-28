"""Cost of a job (D-129): a finished task with hours, who did it, a tractor and an implement.

labour = hours x wage rate; tractor and implement = hours x running cost per hour of each, all
at the rates valid on the job's day. The task stores the person's job and the rates when it is
marked done (D-130), so changing them later leaves its cost as it was. Diesel and parts are not
in it (logged separately). A missing rate is listed, never priced at 0, and a switched-off kind
gives no line at all.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.modules.farms.models import Farm
from app.modules.inputs import calc
from app.modules.inputs.models import CostLine, CostRefKind, CostSource, PriceResource
from app.modules.inputs.rates import RateBook
from app.modules.tasks.models import FarmTask

_ALL = RateBook()


@dataclass(frozen=True)
class JobLine:
    item: str  # person | tractor | implement
    source: CostSource
    hours: Decimal
    dzd_per_h: Decimal
    dzd: Decimal


def take_rates(task: FarmTask, book: RateBook, changed: Collection[str]) -> None:
    """Store on a finished task the person's job and the rates valid on the job's day (D-130).

    Marking done takes everything from today's settings; a later correction takes again only
    what it touches (another person, machine or day). An unfinished task keeps nothing.
    """
    if task.status != "done":
        task.done_role = None
    elif "status" in changed or "done_by_worker_id" in changed:
        task.done_role = book.role(task.done_by_worker_id)
    if task.hours is None or task.job_date is None:
        task.wage_dzd_per_h = task.tractor_dzd_per_h = task.implement_dzd_per_h = None
        return
    again = "status" in changed or "job_date" in changed
    if again or "done_by_worker_id" in changed:
        task.wage_dzd_per_h = book.wage(task.done_by_worker_id, task.job_date, task.done_role)
    if again or "tractor_id" in changed:
        task.tractor_dzd_per_h = _machine_rate(book, task.tractor_id, task.job_date)
    if again or "implement_id" in changed:
        task.implement_dzd_per_h = _machine_rate(book, task.implement_id, task.job_date)


def _machine_rate(book: RateBook, machine_id: uuid.UUID | None, on: date) -> Decimal | None:
    return None if machine_id is None else book.machine(machine_id, on)


def job_lines(
    task: FarmTask, switches: RateBook, *, counted_only: bool
) -> tuple[list[JobLine], set[PriceResource]]:
    """The job's cost lines from its stored rates, and the resources that had no rate."""
    lines: list[JobLine] = []
    missing: set[PriceResource] = set()
    if task.hours is None or task.job_date is None:
        return lines, missing
    wanted = [("person", CostSource.labour, PriceResource.labour_h, task.wage_dzd_per_h)]
    if task.tractor_id is not None:
        rate = task.tractor_dzd_per_h
        wanted.append(("tractor", CostSource.machine, PriceResource.machine_h, rate))
    if task.implement_id is not None:
        rate = task.implement_dzd_per_h
        wanted.append(("implement", CostSource.machine, PriceResource.machine_h, rate))
    for item, source, resource, rate in wanted:
        if counted_only and not switches.counts(source):
            continue
        if rate is None:
            missing.add(resource)
            continue
        lines.append(JobLine(item, source, task.hours, rate, calc.line_cost(task.hours, rate)))
    return lines, missing


def _hash(line: JobLine, task: FarmTask) -> str:
    payload = {
        "item": line.item,
        "qty": format(line.hours, "f"),
        "rate": format(line.dzd_per_h, "f"),
        "date": task.job_date.isoformat() if task.job_date else None,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _drop_lines(db: Session, task_id: uuid.UUID) -> None:
    db.execute(
        delete(CostLine).where(CostLine.ref_kind == CostRefKind.task, CostLine.ref_id == task_id)
    )


def post_job(db: Session, task: FarmTask) -> None:
    """Replace the job's stored lines. Switched-off kinds are stored too; reads skip them."""
    _drop_lines(db, task.id)
    lines, _missing = job_lines(task, _ALL, counted_only=False)
    for line in lines:
        db.add(
            CostLine(
                farm_id=task.farm_id,
                block_id=task.block_id,
                date=task.job_date,
                source=line.source,
                ref_kind=CostRefKind.task,
                ref_id=task.id,
                qty=line.hours,
                unit="h",
                dzd=line.dzd,
                inputs_hash=_hash(line, task),
            )
        )


def fill_missing_rates(db: Session, farm: Farm, book: RateBook) -> None:
    """Give a rate to finished tasks that had none on their day; stored rates never change."""
    unrated = or_(
        FarmTask.wage_dzd_per_h.is_(None),
        and_(FarmTask.tractor_id.is_not(None), FarmTask.tractor_dzd_per_h.is_(None)),
        and_(FarmTask.implement_id.is_not(None), FarmTask.implement_dzd_per_h.is_(None)),
    )
    for task in db.scalars(
        select(FarmTask).where(FarmTask.farm_id == farm.id, FarmTask.hours.is_not(None), unrated)
    ).all():
        if task.job_date is None:
            continue
        if task.wage_dzd_per_h is None:
            task.wage_dzd_per_h = book.wage(task.done_by_worker_id, task.job_date, task.done_role)
        if task.tractor_dzd_per_h is None:
            task.tractor_dzd_per_h = _machine_rate(book, task.tractor_id, task.job_date)
        if task.implement_dzd_per_h is None:
            task.implement_dzd_per_h = _machine_rate(book, task.implement_id, task.job_date)
        post_job(db, task)


def on_task_saved(payload: dict[str, Any]) -> None:
    db: Session = payload["db"]
    task = db.get(FarmTask, payload["task_id"])
    if task is None:
        _drop_lines(db, payload["task_id"])
        return
    post_job(db, task)
