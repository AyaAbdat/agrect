"""Team tasks (D-109) and the job details of a finished task (D-129)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import doneby
from app.core.errors import AppError
from app.core.events import publish
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.equipment.models import Machine, MachineCategory
from app.modules.farms.models import Farm
from app.modules.inputs.jobs import job_lines, take_rates
from app.modules.inputs.rates import RateBook, farm_switches, load_rate_book
from app.modules.labour.models import Worker
from app.modules.registry.models import Block, RecordVersion
from app.modules.tasks.models import FarmTask
from app.modules.tasks.schemas import (
    JobCostLineOut,
    JobCostOut,
    JobIn,
    JobOut,
    TaskIn,
    TaskListOut,
    TaskMachineListOut,
    TaskMachineOut,
    TaskOut,
    TaskPatch,
)

_FIELDS = ("title", "notes", "block_id", "worker_id", "due_on", "status")
_JOB_FIELDS = ("job_date", "hours", "tractor_id", "implement_id")
# Taken when the task is marked done (D-130).
_STORED_FIELDS = ("done_role", "wage_dzd_per_h", "tractor_dzd_per_h", "implement_dzd_per_h")
_JOB_ENTITY = "task_job"


def _today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _check_refs(
    db: Session, farm: Farm, block_id: uuid.UUID | None, worker_id: uuid.UUID | None
) -> None:
    if block_id is not None:
        block = db.get(Block, block_id)
        if block is None or block.farm_id != farm.id:
            raise AppError("block.not_found", 404)
    if worker_id is not None:
        worker = db.get(Worker, worker_id)
        if worker is None or worker.farm_id != farm.id:
            raise AppError("worker.not_found", 404)


def _title(value: str | None) -> str:
    if value is None or value.strip() == "":
        raise AppError("validation_error", 422, {"title": "task.title_required"})
    return value.strip()


# --- job details (D-129) -----------------------------------------------------


def _jsonable(value: object) -> object:
    if value is None:
        return None
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def _job_state(row: FarmTask) -> dict[str, object]:
    fields = (*_JOB_FIELDS, "done_by_worker_id", *_STORED_FIELDS)
    return {field: getattr(row, field) for field in fields}


def _store_rates(
    db: Session, farm: Farm, row: FarmTask, before: dict[str, object], *, status_changed: bool
) -> None:
    """The person's job and the rates of a finished task, for what this save touched (D-130)."""
    changed = {field for field, value in _job_state(row).items() if value != before[field]}
    if status_changed:
        changed.add("status")
    if changed:
        # The row is half changed until its rates are set: do not send it while loading them.
        with db.no_autoflush:
            book = load_rate_book(db, farm)
        take_rates(row, book, changed)


def _machine_error(
    db: Session, farm: Farm, machine_id: uuid.UUID | None, category: MachineCategory
) -> str | None:
    if machine_id is None:
        return None
    machine = db.get(Machine, machine_id)
    if machine is None or machine.farm_id != farm.id:
        return "equipment.machine_not_in_farm"
    return None if machine.category == category else f"task.not_{category.value}"


def _apply_job(db: Session, farm: Farm, row: FarmTask, body: JobIn) -> None:
    """Take the job fields sent, check them together; an unfinished task keeps none."""
    sent = {field: getattr(body, field) for field in _JOB_FIELDS if field in body.model_fields_set}
    if row.status != "done":
        refused = {
            field: "task.job_only_when_done" for field, value in sent.items() if value is not None
        }
        if refused:
            raise AppError("validation_error", 422, refused)
        for field in _JOB_FIELDS:
            setattr(row, field, None)
        return
    for field, value in sent.items():
        setattr(row, field, value)
    errors: dict[str, str] = {}
    if row.hours is None:
        # Clearing the hours clears the job; details without hours are refused.
        if any(sent.get(field) is not None for field in _JOB_FIELDS):
            errors["hours"] = "task.hours_required"
        for field in _JOB_FIELDS:
            setattr(row, field, None)
    else:
        today = _today(farm)
        row.job_date = row.job_date or today
        if row.job_date > today:
            errors["job_date"] = "task.date_in_future"
        for field, category in (
            ("tractor_id", MachineCategory.powered),
            ("implement_id", MachineCategory.implement),
        ):
            code = _machine_error(db, farm, getattr(row, field), category)
            if code is not None:
                errors[field] = code
    if errors:
        raise AppError("validation_error", 422, errors)


def _job_changed(
    db: Session, farm: Farm, user: AppUser, row: FarmTask, before: dict[str, object]
) -> None:
    """History row (old and new values), cost lines and maintenance alerts after a change."""
    after = _job_state(row)
    diff: dict[str, list[Any]] = {
        field: [_jsonable(before[field]), _jsonable(after[field])]
        for field in after
        if before[field] != after[field]
    }
    if diff and (before["hours"] is not None or after["hours"] is not None):
        db.add(
            RecordVersion(
                farm_id=farm.id,
                entity_type=_JOB_ENTITY,
                entity_id=row.id,
                version=row.version,
                changed_fields=list(diff),
                diff=diff,
                user_id=user.id,
                changed_at=datetime.now(UTC),
            )
        )
        schedule_evaluation(db, farm.id, "maintenance")
    db.flush()
    publish("task.saved", {"db": db, "task_id": row.id})


def list_task_machines(db: Session, farm: Farm) -> TaskMachineListOut:
    """Names to pick from on a job; people with tasks may not see the machines part."""
    rows = db.scalars(
        select(Machine).where(Machine.farm_id == farm.id).order_by(Machine.name, Machine.id)
    ).all()
    return TaskMachineListOut(machines=[_machine_brief(row) for row in rows])


def _machine_brief(row: Machine) -> TaskMachineOut:
    return TaskMachineOut(id=row.id, name=row.name, category=MachineCategory(row.category))


def _job_out(
    row: FarmTask, machines: dict[uuid.UUID, Machine], switches: RateBook
) -> JobOut | None:
    if row.hours is None or row.job_date is None:
        return None
    lines, missing = job_lines(row, switches, counted_only=True)
    tractor = machines.get(row.tractor_id) if row.tractor_id else None
    implement = machines.get(row.implement_id) if row.implement_id else None
    return JobOut(
        date=row.job_date,
        hours=row.hours,
        tractor=_machine_brief(tractor) if tractor is not None else None,
        implement=_machine_brief(implement) if implement is not None else None,
        cost=JobCostOut(
            lines=[
                JobCostLineOut(
                    item=line.item,  # type: ignore[arg-type]
                    source=line.source.value,  # type: ignore[arg-type]
                    hours=line.hours,
                    dzd_per_h=line.dzd_per_h,
                    dzd=line.dzd,
                )
                for line in lines
            ],
            total_dzd=sum((line.dzd for line in lines), Decimal(0)) if lines else None,
            missing_prices=sorted(f"resource.{resource.value}" for resource in missing),
            labour_counted=switches.count_labour,
            equipment_counted=switches.count_equipment,
        ),
    )


def _outs(db: Session, farm: Farm, rows: list[FarmTask]) -> list[TaskOut]:
    today = _today(farm)
    block_ids = {row.block_id for row in rows if row.block_id}
    worker_ids = {row.worker_id for row in rows if row.worker_id}
    blocks = (
        dict(db.execute(select(Block.id, Block.name).where(Block.id.in_(block_ids))).all())
        if block_ids
        else {}
    )
    workers = (
        dict(db.execute(select(Worker.id, Worker.name).where(Worker.id.in_(worker_ids))).all())
        if worker_ids
        else {}
    )
    machine_ids = {ref for row in rows for ref in (row.tractor_id, row.implement_id) if ref}
    machines = (
        {
            machine.id: machine
            for machine in db.scalars(select(Machine).where(Machine.id.in_(machine_ids))).all()
        }
        if machine_ids
        else {}
    )
    switches = farm_switches(farm)
    return [
        TaskOut(
            id=row.id,
            title=row.title,
            notes=row.notes,
            block_id=row.block_id,
            block_name=blocks.get(row.block_id) if row.block_id else None,
            worker_id=row.worker_id,
            worker_name=workers.get(row.worker_id) if row.worker_id else None,
            due_on=row.due_on,
            overdue=row.status != "done" and row.due_on is not None and row.due_on < today,
            status=row.status,  # type: ignore[arg-type]
            done_at=row.done_at,
            version=row.version,
            created_at=row.created_at,
            done_by=doneby.out(db, row.done_by_worker_id, row.created_by)
            if row.status == "done"
            else None,
            job=_job_out(row, machines, switches),
        )
        for row in rows
    ]


def list_tasks(
    db: Session, farm: Farm, block_id: uuid.UUID | None, worker_id: uuid.UUID | None
) -> TaskListOut:
    stmt = select(FarmTask).where(FarmTask.farm_id == farm.id)
    if block_id is not None:
        stmt = stmt.where(FarmTask.block_id == block_id)
    if worker_id is not None:
        stmt = stmt.where(FarmTask.worker_id == worker_id)
    rows = list(
        db.scalars(
            stmt.order_by(FarmTask.due_on.asc().nulls_last(), FarmTask.created_at, FarmTask.id)
        ).all()
    )
    return TaskListOut(tasks=_outs(db, farm, rows))


def create_task(db: Session, farm: Farm, user: AppUser, body: TaskIn) -> TaskOut:
    _check_refs(db, farm, body.block_id, body.worker_id)
    row = FarmTask(
        farm_id=farm.id,
        title=_title(body.title),
        notes=(body.notes or "").strip() or None,
        block_id=body.block_id,
        worker_id=body.worker_id,
        due_on=body.due_on,
        status=body.status,
        done_at=datetime.now(UTC) if body.status == "done" else None,
        created_by=user.id,
        done_by_worker_id=doneby.resolve(db, farm.id, user, body.done_by_worker_id)
        if body.status == "done"
        else None,
    )
    before = _job_state(FarmTask())
    _apply_job(db, farm, row, body)
    _store_rates(db, farm, row, before, status_changed=True)
    row.version = 1
    db.add(row)
    db.flush()
    _job_changed(db, farm, user, row, before)
    db.commit()
    db.refresh(row)
    return _outs(db, farm, [row])[0]


def _task_or_404(db: Session, farm: Farm, task_id: uuid.UUID) -> FarmTask:
    row = db.get(FarmTask, task_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("task.not_found", 404)
    return row


def update_task(
    db: Session,
    farm: Farm,
    user: AppUser,
    task_id: uuid.UUID,
    body: TaskPatch,
    if_match: str | None,
) -> TaskOut:
    row = _task_or_404(db, farm, task_id)
    _require_if_match(row.version, if_match)
    if "block_id" in body.model_fields_set or "worker_id" in body.model_fields_set:
        _check_refs(db, farm, body.block_id, body.worker_id)
    changed = False
    before = _job_state(row)
    old_status = row.status
    for field in _FIELDS:
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        if field == "title":
            value = _title(value)
        elif field == "notes":
            value = (value or "").strip() or None
        elif field == "status" and value is None:
            continue
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
            if field == "status":
                row.done_at = datetime.now(UTC) if value == "done" else None
                row.done_by_worker_id = (
                    doneby.resolve(db, farm.id, user, None)
                    if value == "done" and "done_by_worker_id" not in body.model_fields_set
                    else None
                )
    if "done_by_worker_id" in body.model_fields_set and row.status == "done":
        chosen = doneby.resolve(db, farm.id, user, body.done_by_worker_id)
        if row.done_by_worker_id != chosen:
            row.done_by_worker_id = chosen
            changed = True
    _apply_job(db, farm, row, body)
    _store_rates(db, farm, row, before, status_changed=row.status != old_status)
    if changed or _job_state(row) != before:
        row.version += 1
        row.updated_at = datetime.now(UTC)
        _job_changed(db, farm, user, row, before)
    db.commit()
    db.refresh(row)
    return _outs(db, farm, [row])[0]


def delete_task(
    db: Session, farm: Farm, user: AppUser, task_id: uuid.UUID, if_match: str | None
) -> None:
    """Delete a task; a job's hours leave the hour meter and its cost lines go with it."""
    row = _task_or_404(db, farm, task_id)
    _require_if_match(row.version, if_match)
    before = _job_state(row)
    if row.hours is not None:
        db.add(
            RecordVersion(
                farm_id=farm.id,
                entity_type=_JOB_ENTITY,
                entity_id=row.id,
                version=row.version + 1,
                changed_fields=["deleted"],
                diff={field: [_jsonable(value), None] for field, value in before.items()},
                user_id=user.id,
                changed_at=datetime.now(UTC),
            )
        )
        schedule_evaluation(db, farm.id, "maintenance")
    db.delete(row)
    db.flush()
    publish("task.saved", {"db": db, "task_id": task_id})
    db.commit()
