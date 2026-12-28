"""Machine upkeep log (D-128): genset refuel, oil change, parts and repair, with done by.

The maintenance schedule (interval tasks) says what is due; this log is what was done.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import doneby
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.equipment.models import MachineCategory, MachineUpkeep
from app.modules.equipment.schemas import UpkeepIn, UpkeepListOut, UpkeepOut
from app.modules.equipment.service import _clean, _machine_or_404


def _out(db: Session, row: MachineUpkeep) -> UpkeepOut:
    return UpkeepOut(
        id=row.id,
        machine_id=row.machine_id,
        kind=row.kind,  # type: ignore[arg-type]
        date=row.date,
        fuel_l=row.fuel_l,
        engine_hours=row.engine_hours,
        parts=row.parts,
        notes=row.notes,
        done_by=doneby.out(db, row.done_by_worker_id, row.entered_by),
        entered_by=row.entered_by,
        version=row.version,
        created_at=row.created_at,
    )


def list_upkeep(db: Session, user: AppUser, machine_id: uuid.UUID) -> UpkeepListOut:
    machine, farm = _machine_or_404(db, user, machine_id)
    rows = db.scalars(
        select(MachineUpkeep)
        .where(MachineUpkeep.machine_id == machine.id, MachineUpkeep.farm_id == farm.id)
        .order_by(MachineUpkeep.date.desc(), MachineUpkeep.created_at.desc())
    ).all()
    return UpkeepListOut(entries=[_out(db, row) for row in rows])


def create_upkeep(db: Session, user: AppUser, machine_id: uuid.UUID, body: UpkeepIn) -> UpkeepOut:
    machine, farm = _machine_or_404(db, user, machine_id)
    errors: dict[str, str] = {}
    if body.kind == "refuel" and body.fuel_l is None:
        errors["fuel_l"] = "upkeep.fuel_required"
    if body.kind != "refuel" and body.fuel_l is not None:
        errors["fuel_l"] = "upkeep.fuel_only_refuel"
    if machine.category == MachineCategory.implement:
        for field in ("fuel_l", "engine_hours"):
            if getattr(body, field) is not None:
                errors[field] = "equipment.implement_no_engine"
    if errors:
        raise AppError("validation_error", 422, errors)
    row = MachineUpkeep(
        farm_id=farm.id,
        machine_id=machine.id,
        kind=body.kind,
        date=body.date,
        fuel_l=body.fuel_l,
        engine_hours=body.engine_hours,
        parts=_clean(body.parts),
        notes=_clean(body.notes),
        done_by_worker_id=doneby.resolve(db, farm.id, user, body.done_by_worker_id),
        entered_by=user.id,
        version=1,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(db, row)
