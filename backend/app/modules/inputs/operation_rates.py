"""Rates a journal operation was valued with (D-131), stored when it is saved.

Each named person keeps their job and wage per hour, people counted without names the farm's
labour price, and each machine its running cost per hour. Costs read these values, so changing
a rate or a person's job later leaves past costs as they were. An empty rate means none was
valid on the operation's day; only empty rates are ever filled later.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app.modules.equipment.models import MachineUse
from app.modules.inputs.models import PriceResource
from app.modules.inputs.rates import RateBook
from app.modules.labour.models import LabourLog, OperationWage
from app.modules.operations.models import Operation

# The farm-wide price per hour, used where a person or machine has no rate of its own.
HourPrice = Callable[[PriceResource, date], Decimal | None]


def _uses(db: Session, operation_id: uuid.UUID) -> list[MachineUse]:
    stmt = select(MachineUse).where(MachineUse.operation_id == operation_id)
    return list(db.scalars(stmt.order_by(MachineUse.id)).all())


def _log(db: Session, operation_id: uuid.UUID) -> LabourLog | None:
    return db.scalar(select(LabourLog).where(LabourLog.operation_id == operation_id))


def _wages(db: Session, log: LabourLog) -> dict[uuid.UUID, OperationWage]:
    rows = db.scalars(select(OperationWage).where(OperationWage.labour_log_id == log.id)).all()
    return {row.worker_id: row for row in rows}


def clear_rates(db: Session, operation: Operation) -> None:
    """Forget the rates (not the jobs) of an operation moved to another day."""
    for use in _uses(db, operation.id):
        use.dzd_per_h = None
    log = _log(db, operation.id)
    if log is not None:
        log.heads_dzd_per_h = None
        for wage in _wages(db, log).values():
            wage.dzd_per_h = None
    db.flush()


def take_rates(db: Session, operation: Operation, book: RateBook, hour_price: HourPrice) -> None:
    """Store the rates valid on the operation's day where none is stored yet.

    People and machines that stay on the operation keep theirs; those taken off lose them.
    """
    on = operation.date
    for use in _uses(db, operation.id):
        if use.dzd_per_h is None:
            own = book.machine(use.machine_id, on)
            use.dzd_per_h = own if own is not None else hour_price(PriceResource.machine_h, on)
    log = _log(db, operation.id)
    if log is not None:
        _take_wages(db, log, on, book, hour_price)
    db.flush()


def _take_wages(
    db: Session, log: LabourLog, on: date, book: RateBook, hour_price: HourPrice
) -> None:
    stored = _wages(db, log)
    named = list(log.worker_ids or [])
    for worker_id, wage in stored.items():
        if worker_id not in named:
            db.delete(wage)
    for worker_id in named:
        row = stored.get(worker_id)
        if row is None:
            role = book.role(worker_id)
            if role is None:
                continue
            row = OperationWage(
                farm_id=log.farm_id, labour_log_id=log.id, worker_id=worker_id, role=role
            )
            db.add(row)
        if row.dzd_per_h is None:
            own = book.wage(worker_id, on, row.role)
            row.dzd_per_h = own if own is not None else hour_price(PriceResource.labour_h, on)
    if named:
        log.heads_dzd_per_h = None
    elif log.heads_dzd_per_h is None:
        log.heads_dzd_per_h = hour_price(PriceResource.labour_h, on)


def labour_hours_by_rate(db: Session, operation_id: uuid.UUID) -> dict[Decimal, Decimal]:
    """Hours of people at each stored rate; hours without a rate are left out."""
    log = _log(db, operation_id)
    if log is None:
        return {}
    if not log.worker_ids:
        return {} if log.heads_dzd_per_h is None else {log.heads_dzd_per_h: log.total_hours}
    return _sum_hours((row.dzd_per_h, log.hours_each) for row in _wages(db, log).values())


def machine_hours_by_rate(uses: Iterable[MachineUse]) -> dict[Decimal, Decimal]:
    """Machine hours at each stored rate; hours without a rate are left out."""
    return _sum_hours((use.dzd_per_h, use.hours) for use in uses)


def _sum_hours(rows: Iterable[tuple[Decimal | None, Decimal]]) -> dict[Decimal, Decimal]:
    found: dict[Decimal, Decimal] = defaultdict(Decimal)
    for rate, hours in rows:
        if rate is not None:
            found[rate] += hours
    return dict(found)


def _unrated_log() -> ColumnElement[bool]:
    """Labour logs with a person, or a head count, that has no stored rate."""
    rated = (
        select(func.count())
        .select_from(OperationWage)
        .where(OperationWage.labour_log_id == LabourLog.id, OperationWage.dzd_per_h.is_not(None))
        .correlate(LabourLog)
        .scalar_subquery()
    )
    named = func.cardinality(LabourLog.worker_ids)
    return or_(and_(named == 0, LabourLog.heads_dzd_per_h.is_(None)), named > rated)


def unrated_labour(db: Session, operation_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """The operations among these whose labour has no stored rate for someone."""
    return set(
        db.scalars(
            select(LabourLog.operation_id).where(
                LabourLog.operation_id.in_(list(operation_ids)), _unrated_log()
            )
        ).all()
    )


def unrated_operations(db: Session, farm_id: uuid.UUID) -> set[uuid.UUID]:
    """Every operation of the farm still missing a wage or a machine rate."""
    labour = select(LabourLog.operation_id).where(LabourLog.farm_id == farm_id, _unrated_log())
    machines = select(MachineUse.operation_id).where(
        MachineUse.farm_id == farm_id, MachineUse.dzd_per_h.is_(None)
    )
    return set(db.scalars(labour).all()) | set(db.scalars(machines).all())


def stored_rates(db: Session, operation_id: uuid.UUID) -> dict[str, str | None]:
    """The stored jobs and rates by name, for the history of a change."""
    out: dict[str, str | None] = {}
    log = _log(db, operation_id)
    if log is not None:
        if log.heads_dzd_per_h is not None:
            out["heads_wage_dzd_per_h"] = format(log.heads_dzd_per_h, "f")
        for worker_id, wage in _wages(db, log).items():
            out[f"role:{worker_id}"] = wage.role.value
            out[f"wage_dzd_per_h:{worker_id}"] = _text(wage.dzd_per_h)
    for use in _uses(db, operation_id):
        out[f"machine_dzd_per_h:{use.machine_id}"] = _text(use.dzd_per_h)
    return out


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")
