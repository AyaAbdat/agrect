"""Cost settings (D-129): the two count switches, running cost per machine and wage rates.

Rates are dated: a record is valued at the rate valid on its day (``calc.rate_on``). A wage is
the person's own rate, else the rate of their job. Turning a switch off keeps the rates and
the stored cost lines; reads leave them out of every total (``RateBook.counts``).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import farm_allowed, require_money
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.equipment.models import Machine, MachineRate
from app.modules.farms.models import Farm
from app.modules.inputs import calc
from app.modules.inputs.models import CostSource
from app.modules.inputs.schemas import (
    CostSettingsIn,
    CostSettingsOut,
    MachineRateIn,
    MachineRateListOut,
    MachineRateOut,
    RatePatch,
    WorkerRateIn,
    WorkerRateListOut,
    WorkerRateOut,
)
from app.modules.labour.models import Worker, WorkerRate, WorkerRole
from app.modules.registry.models import RecordVersion

_SETTINGS_ENTITY = "cost_settings"
_MACHINE_RATE_ENTITY = "machine_rate"
_WORKER_RATE_ENTITY = "worker_rate"
_RATE_FIELDS = ("valid_from", "dzd_per_h")

_Pairs = list[tuple[date, Decimal]]


class RateBook:
    """A farm's dated rates and count switches, loaded once."""

    def __init__(
        self,
        *,
        machine_rates: Iterable[MachineRate] = (),
        worker_rates: Iterable[WorkerRate] = (),
        roles: dict[uuid.UUID, WorkerRole] | None = None,
        count_labour: bool = True,
        count_equipment: bool = True,
    ) -> None:
        self.count_labour = count_labour
        self.count_equipment = count_equipment
        self._roles = roles or {}
        self._machines: dict[uuid.UUID, _Pairs] = defaultdict(list)
        self._people: dict[uuid.UUID, _Pairs] = defaultdict(list)
        self._jobs: dict[WorkerRole, _Pairs] = defaultdict(list)
        for rate in machine_rates:
            self._machines[rate.machine_id].append((rate.valid_from, rate.dzd_per_h))
        for wage in worker_rates:
            if wage.worker_id is not None:
                self._people[wage.worker_id].append((wage.valid_from, wage.dzd_per_h))
            elif wage.role is not None:
                self._jobs[wage.role].append((wage.valid_from, wage.dzd_per_h))

    def machine(self, machine_id: uuid.UUID, on: date) -> Decimal | None:
        return calc.rate_on(self._machines.get(machine_id, []), on)

    def role(self, worker_id: uuid.UUID | None) -> WorkerRole | None:
        """The person's current job; no person = the owner (D-125)."""
        return WorkerRole.owner if worker_id is None else self._roles.get(worker_id)

    def wage(
        self, worker_id: uuid.UUID | None, on: date, role: WorkerRole | None = None
    ) -> Decimal | None:
        """The person's own rate, else the rate of ``role`` (default: their current job)."""
        if worker_id is not None:
            own = calc.rate_on(self._people.get(worker_id, []), on)
            if own is not None:
                return own
        job = role if role is not None else self.role(worker_id)
        return None if job is None else calc.rate_on(self._jobs.get(job, []), on)

    def counts(self, source: CostSource) -> bool:
        """False for labour or machine hours when the farm treats them as a fixed cost."""
        if source == CostSource.labour:
            return self.count_labour
        if source == CostSource.machine:
            return self.count_equipment
        return True


def load_rate_book(db: Session, farm: Farm) -> RateBook:
    """Every rate, person's job and switch of the farm in three queries."""
    roles = db.execute(select(Worker.id, Worker.role).where(Worker.farm_id == farm.id)).all()
    return RateBook(
        machine_rates=db.scalars(select(MachineRate).where(MachineRate.farm_id == farm.id)).all(),
        worker_rates=db.scalars(select(WorkerRate).where(WorkerRate.farm_id == farm.id)).all(),
        roles={worker_id: role for worker_id, role in roles},
        count_labour=farm.count_labour,
        count_equipment=farm.count_equipment,
    )


def farm_switches(farm: Farm) -> RateBook:
    """The farm's count switches without loading the rates."""
    return RateBook(count_labour=farm.count_labour, count_equipment=farm.count_equipment)


def farm_counts(farm: Farm, source: CostSource) -> bool:
    return farm_switches(farm).counts(source)


# --- helpers -----------------------------------------------------------------


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _reason(reason: str | None) -> str:
    cleaned = (reason or "").strip()
    if cleaned == "":
        raise AppError("validation_error", 422, {"reason": "record.reason_required"})
    return cleaned


def _record(
    db: Session,
    user: AppUser,
    farm_id: uuid.UUID,
    entity: str,
    entity_id: uuid.UUID,
    version: int,
    changed: list[str],
    reason: str | None = None,
    diff: dict[str, list[Any]] | None = None,
) -> None:
    db.add(
        RecordVersion(
            farm_id=farm_id,
            entity_type=entity,
            entity_id=entity_id,
            version=version,
            changed_fields=changed,
            reason=reason,
            diff=diff,
            user_id=user.id,
            changed_at=datetime.now(UTC),
        )
    )


def _flush_rate(db: Session) -> None:
    """One rate per person, job or machine and start date."""
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError("validation_error", 422, {"valid_from": "rate.date_taken"}) from None


# --- switches ----------------------------------------------------------------


def read_cost_settings(farm: Farm) -> CostSettingsOut:
    return CostSettingsOut(
        count_labour=farm.count_labour, count_equipment=farm.count_equipment, version=farm.version
    )


def put_cost_settings(
    db: Session, farm: Farm, user: AppUser, body: CostSettingsIn, if_match: str | None
) -> CostSettingsOut:
    _require_if_match(farm.version, if_match)
    diff: dict[str, list[Any]] = {}
    for field in ("count_labour", "count_equipment"):
        old, new = getattr(farm, field), getattr(body, field)
        if old != new:
            diff[field] = [old, new]
            setattr(farm, field, new)
    if diff:
        farm.version += 1
        farm.updated_at = datetime.now(UTC)
        _record(db, user, farm.id, _SETTINGS_ENTITY, farm.id, farm.version, list(diff), None, diff)
        db.commit()
        db.refresh(farm)
    return read_cost_settings(farm)


# --- machine rates -----------------------------------------------------------

Recost = Callable[[Session, Farm], None]


def _machine_rate_out(row: MachineRate, name: str) -> MachineRateOut:
    return MachineRateOut(
        id=row.id,
        machine_id=row.machine_id,
        machine_name=name,
        valid_from=row.valid_from,
        dzd_per_h=row.dzd_per_h,
        version=row.version,
    )


def list_machine_rates(db: Session, farm: Farm) -> MachineRateListOut:
    rows = db.execute(
        select(MachineRate, Machine.name)
        .join(Machine, Machine.id == MachineRate.machine_id)
        .where(MachineRate.farm_id == farm.id)
        .order_by(Machine.name, MachineRate.valid_from.desc())
    ).all()
    return MachineRateListOut(rates=[_machine_rate_out(row, name) for row, name in rows])


def create_machine_rate(
    db: Session, farm: Farm, user: AppUser, body: MachineRateIn, recost: Recost
) -> MachineRateOut:
    machine = db.get(Machine, body.machine_id)
    if machine is None or machine.farm_id != farm.id:
        raise AppError("validation_error", 422, {"machine_id": "equipment.machine_not_in_farm"})
    row = MachineRate(
        farm_id=farm.id,
        machine_id=machine.id,
        valid_from=body.valid_from,
        dzd_per_h=body.dzd_per_h,
        version=1,
    )
    name = machine.name
    db.add(row)
    _flush_rate(db)
    _record(db, user, farm.id, _MACHINE_RATE_ENTITY, row.id, 1, list(_RATE_FIELDS))
    recost(db, farm)
    db.commit()
    db.refresh(row)
    return _machine_rate_out(row, name)


def _rate_or_404[T: (MachineRate, WorkerRate)](
    db: Session, user: AppUser, model: type[T], rate_id: uuid.UUID
) -> tuple[T, Farm]:
    row = db.get(model, rate_id)
    farm = db.get(Farm, row.farm_id) if row is not None else None
    if row is None or farm is None or not farm_allowed(db, user, farm):
        raise AppError("rate.not_found", 404)
    require_money("fuel_genset" if model is MachineRate else "wages")
    return row, farm


def _patch(
    db: Session,
    user: AppUser,
    row: MachineRate | WorkerRate,
    entity: str,
    body: RatePatch,
    if_match: str | None,
) -> None:
    _require_if_match(row.version, if_match)
    reason = _reason(body.reason)
    changed = []
    for field in _RATE_FIELDS:
        value = getattr(body, field)
        if value is not None and value != getattr(row, field):
            setattr(row, field, value)
            changed.append(field)
    row.version += 1
    row.updated_at = datetime.now(UTC)
    farm_id, rate_id, version = row.farm_id, row.id, row.version
    _flush_rate(db)
    _record(db, user, farm_id, entity, rate_id, version, changed, reason)


def _delete(
    db: Session,
    user: AppUser,
    row: MachineRate | WorkerRate,
    entity: str,
    if_match: str | None,
    reason: str | None,
) -> None:
    _require_if_match(row.version, if_match)
    cleaned = _reason(reason)
    _record(db, user, row.farm_id, entity, row.id, row.version + 1, ["deleted"], cleaned)
    db.delete(row)
    db.flush()


def update_machine_rate(
    db: Session,
    user: AppUser,
    rate_id: uuid.UUID,
    body: RatePatch,
    if_match: str | None,
    recost: Recost,
) -> MachineRateOut:
    row, farm = _rate_or_404(db, user, MachineRate, rate_id)
    _patch(db, user, row, _MACHINE_RATE_ENTITY, body, if_match)
    recost(db, farm)
    db.commit()
    db.refresh(row)
    machine = db.get(Machine, row.machine_id)
    return _machine_rate_out(row, machine.name if machine is not None else "")


def delete_machine_rate(
    db: Session,
    user: AppUser,
    rate_id: uuid.UUID,
    if_match: str | None,
    reason: str | None,
    recost: Recost,
) -> None:
    row, farm = _rate_or_404(db, user, MachineRate, rate_id)
    _delete(db, user, row, _MACHINE_RATE_ENTITY, if_match, reason)
    recost(db, farm)
    db.commit()


# --- wage rates --------------------------------------------------------------


def _worker_rate_out(row: WorkerRate, name: str | None) -> WorkerRateOut:
    return WorkerRateOut(
        id=row.id,
        worker_id=row.worker_id,
        worker_name=name,
        role=row.role,
        valid_from=row.valid_from,
        dzd_per_h=row.dzd_per_h,
        version=row.version,
    )


def list_worker_rates(db: Session, farm: Farm) -> WorkerRateListOut:
    rows = db.execute(
        select(WorkerRate, Worker.name)
        .outerjoin(Worker, Worker.id == WorkerRate.worker_id)
        .where(WorkerRate.farm_id == farm.id)
        .order_by(Worker.name.asc().nulls_first(), WorkerRate.role, WorkerRate.valid_from.desc())
    ).all()
    return WorkerRateListOut(rates=[_worker_rate_out(row, name) for row, name in rows])


def create_worker_rate(
    db: Session, farm: Farm, user: AppUser, body: WorkerRateIn, recost: Recost
) -> WorkerRateOut:
    if (body.worker_id is None) == (body.role is None):
        raise AppError("validation_error", 422, {"worker_id": "rate.person_or_job"})
    name: str | None = None
    if body.worker_id is not None:
        worker = db.get(Worker, body.worker_id)
        if worker is None or worker.farm_id != farm.id:
            raise AppError("validation_error", 422, {"worker_id": "labour.worker_not_in_farm"})
        name = worker.name
    row = WorkerRate(
        farm_id=farm.id,
        worker_id=body.worker_id,
        role=body.role,
        valid_from=body.valid_from,
        dzd_per_h=body.dzd_per_h,
        version=1,
    )
    db.add(row)
    _flush_rate(db)
    _record(db, user, farm.id, _WORKER_RATE_ENTITY, row.id, 1, list(_RATE_FIELDS))
    recost(db, farm)
    db.commit()
    db.refresh(row)
    return _worker_rate_out(row, name)


def update_worker_rate(
    db: Session,
    user: AppUser,
    rate_id: uuid.UUID,
    body: RatePatch,
    if_match: str | None,
    recost: Recost,
) -> WorkerRateOut:
    row, farm = _rate_or_404(db, user, WorkerRate, rate_id)
    _patch(db, user, row, _WORKER_RATE_ENTITY, body, if_match)
    recost(db, farm)
    db.commit()
    db.refresh(row)
    worker = db.get(Worker, row.worker_id) if row.worker_id is not None else None
    return _worker_rate_out(row, worker.name if worker is not None else None)


def delete_worker_rate(
    db: Session,
    user: AppUser,
    rate_id: uuid.UUID,
    if_match: str | None,
    reason: str | None,
    recost: Recost,
) -> None:
    row, farm = _rate_or_404(db, user, WorkerRate, rate_id)
    _delete(db, user, row, _WORKER_RATE_ENTITY, if_match, reason)
    recost(db, farm)
    db.commit()
