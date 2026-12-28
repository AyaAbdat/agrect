"""Center pivot settings, speed calibration, hour meter and settings history (D-127).

Every change bumps pivot.version (the If-Match value) and writes one record_version row
with changed_fields, the old and new value of each field (diff) and the user.
"""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import current_access
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.equipment.models import Machine, MachineCategory
from app.modules.pivots import calc
from app.modules.pivots.models import Pivot, PivotDirection, PivotSpeedCalibration
from app.modules.pivots.schemas import (
    CalibrationIn,
    CalibrationOut,
    CalibrationRow,
    HourMeterIn,
    PivotHistoryOut,
    PivotIn,
    PivotOut,
    PivotSources,
    SpeedOut,
)
from app.modules.registry.models import Block, IrrigationKind, RecordVersion

PIVOT_ENTITY = "pivot"
CALIBRATION_ENTITY = "pivot_calibration"
HOUR_METER_ENTITY = "pivot_hour_meter"
# D-128: the hour meter moved by a pivot log (create, edit or delete).
HOUR_METER_LOG_ENTITY = "pivot_hour_meter_log"
_ENTITIES = (PIVOT_ENTITY, CALIBRATION_ENTITY, HOUR_METER_ENTITY, HOUR_METER_LOG_ENTITY)

_SETTINGS = (
    "name",
    "default_direction",
    "flow_l_s",
    "nozzle_count",
    "nozzle_type",
    "pressure_bar",
    "end_gun",
    "overhang_m",
    "fertigation_tank_l",
    "genset_machine_id",
)
_TWO_PLACES = Decimal("0.01")


def _clean_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    cleaned = reason.strip()
    return cleaned or None


def _jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _same(left: object, right: object) -> bool:
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left == right
    return _jsonable(left) == _jsonable(right)


def _diff(before: dict[str, object], after: dict[str, object]) -> dict[str, list[object]]:
    return {
        field: [_jsonable(before.get(field)), _jsonable(after.get(field))]
        for field in sorted(set(before) | set(after))
        if not _same(before.get(field), after.get(field))
    }


def _load_pivot(db: Session, block: Block) -> Pivot | None:
    return db.scalar(select(Pivot).where(Pivot.block_id == block.id))


def _require_pivot(db: Session, block: Block) -> Pivot:
    pivot = _load_pivot(db, block)
    if pivot is None:
        raise AppError("pivot.not_set", 404)
    return pivot


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None:
        raise AppError("conflict.version_required", 428)
    if if_match.strip().strip('"') != str(version):
        raise AppError("conflict.version", 409)


def _record(
    db: Session,
    pivot: Pivot,
    user: AppUser,
    entity_type: str,
    diff: dict[str, list[object]],
    reason: str | None,
) -> None:
    pivot.version += 1
    pivot.updated_at = datetime.now(UTC)
    db.add(
        RecordVersion(
            farm_id=pivot.farm_id,
            entity_type=entity_type,
            entity_id=pivot.id,
            version=pivot.version,
            changed_fields=list(diff),
            diff=diff,
            reason=_clean_reason(reason),
            user_id=user.id,
            changed_at=datetime.now(UTC),
        )
    )


def to_pivot_out(pivot: Pivot) -> PivotOut:
    return PivotOut(
        id=pivot.id,
        block_id=pivot.block_id,
        name=pivot.name,
        default_direction=pivot.default_direction.value,
        flow_l_s=pivot.flow_l_s,
        hour_meter_h=pivot.hour_meter_h,
        hour_meter_set_at=pivot.hour_meter_set_at,
        nozzle_count=pivot.nozzle_count,
        nozzle_type=pivot.nozzle_type,
        pressure_bar=pivot.pressure_bar,
        end_gun=pivot.end_gun,
        overhang_m=pivot.overhang_m,
        fertigation_tank_l=pivot.fertigation_tank_l,
        genset_machine_id=pivot.genset_machine_id,
        version=pivot.version,
        sources=PivotSources(hour_meter_h=_hour_meter_source(pivot)),
    )


def _hour_meter_source(pivot: Pivot) -> str:
    """calculated once logs have moved the meter after its last manual set (D-128)."""
    from sqlalchemy.orm import object_session

    db = object_session(pivot)
    if db is None or pivot.hour_meter_h is None:
        return "entered"
    stmt = select(RecordVersion.id).where(
        RecordVersion.farm_id == pivot.farm_id,
        RecordVersion.entity_type == HOUR_METER_LOG_ENTITY,
        RecordVersion.entity_id == pivot.id,
    )
    if pivot.hour_meter_set_at is not None:
        stmt = stmt.where(RecordVersion.changed_at >= pivot.hour_meter_set_at)
    return "calculated" if db.scalar(stmt.limit(1)) is not None else "entered"


def read_pivot(db: Session, block: Block) -> PivotOut:
    return to_pivot_out(_require_pivot(db, block))


def _settings_of(pivot: Pivot | None) -> dict[str, object]:
    if pivot is None:
        return {}
    return {field: getattr(pivot, field) for field in _SETTINGS}


def put_pivot(
    db: Session, block: Block, user: AppUser, body: PivotIn, if_match: str | None
) -> PivotOut:
    """Create or replace the pivot settings of a pivot block. A first save needs no If-Match."""
    if block.irrigation_kind != IrrigationKind.pivot:
        raise AppError("validation_error", 422, {"irrigation_kind": "pivot.not_a_pivot"})
    pivot = _load_pivot(db, block)
    if pivot is not None:
        _require_if_match(pivot.version, if_match)
    if body.genset_machine_id is not None:
        machine = db.get(Machine, body.genset_machine_id)
        if machine is None or machine.farm_id != block.farm_id:
            raise AppError("validation_error", 422, {"genset_machine_id": "pivot.genset_not_found"})
        if machine.category == MachineCategory.implement:
            raise AppError(
                "validation_error", 422, {"genset_machine_id": "equipment.implement_no_engine"}
            )
    before = _settings_of(pivot)
    if pivot is None:
        pivot = Pivot(farm_id=block.farm_id, block_id=block.id, name=body.name, version=0)
        db.add(pivot)
    pivot.name = body.name.strip()
    pivot.default_direction = PivotDirection(body.default_direction)
    pivot.flow_l_s = body.flow_l_s
    pivot.nozzle_count = body.nozzle_count
    pivot.nozzle_type = _clean_reason(body.nozzle_type)
    pivot.pressure_bar = body.pressure_bar
    pivot.end_gun = body.end_gun
    pivot.overhang_m = body.overhang_m
    pivot.fertigation_tank_l = body.fertigation_tank_l
    pivot.genset_machine_id = body.genset_machine_id
    diff = _diff(before, _settings_of(pivot))
    if diff:
        db.flush()
        _record(db, pivot, user, PIVOT_ENTITY, diff, body.reason)
    try:
        db.commit()
    except IntegrityError:
        # Two first saves at once: the unique block_id keeps one; the other is a conflict.
        db.rollback()
        raise AppError("conflict.version", 409) from None
    db.refresh(pivot)
    return to_pivot_out(pivot)


def _calibration(db: Session, pivot: Pivot) -> list[PivotSpeedCalibration]:
    return list(
        db.scalars(
            select(PivotSpeedCalibration)
            .where(PivotSpeedCalibration.pivot_id == pivot.id)
            .order_by(PivotSpeedCalibration.speed_pct)
        ).all()
    )


def _calibration_out(pivot: Pivot, rows: list[PivotSpeedCalibration]) -> CalibrationOut:
    return CalibrationOut(
        rows=[
            CalibrationRow(speed_pct=row.speed_pct, hours_per_circle=row.hours_per_circle)
            for row in rows
        ],
        version=pivot.version,
    )


def read_calibration(db: Session, block: Block) -> CalibrationOut:
    pivot = _require_pivot(db, block)
    return _calibration_out(pivot, _calibration(db, pivot))


def put_calibration(
    db: Session, block: Block, user: AppUser, body: CalibrationIn, if_match: str | None
) -> CalibrationOut:
    """Replace the whole speed calibration table (speed % -> hours per circle)."""
    pivot = _require_pivot(db, block)
    _require_if_match(pivot.version, if_match)
    seen: set[int] = set()
    for row in body.rows:
        if row.speed_pct in seen:
            raise AppError("validation_error", 422, {"rows": "pivot.duplicate_speed"})
        seen.add(row.speed_pct)
    old = _calibration(db, pivot)
    before: dict[str, object] = {f"speed_{row.speed_pct}": row.hours_per_circle for row in old}
    after: dict[str, object] = {f"speed_{row.speed_pct}": row.hours_per_circle for row in body.rows}
    diff = _diff(before, after)
    if diff:
        for row in old:
            db.delete(row)
        db.flush()
        for row in sorted(body.rows, key=lambda item: item.speed_pct):
            db.add(
                PivotSpeedCalibration(
                    farm_id=pivot.farm_id,
                    pivot_id=pivot.id,
                    speed_pct=row.speed_pct,
                    hours_per_circle=row.hours_per_circle,
                )
            )
        _record(db, pivot, user, CALIBRATION_ENTITY, diff, body.reason)
    db.commit()
    db.refresh(pivot)
    return _calibration_out(pivot, _calibration(db, pivot))


def put_hour_meter(
    db: Session, block: Block, user: AppUser, body: HourMeterIn, if_match: str | None
) -> PivotOut:
    """Manual correction of the hour meter; the reason is required."""
    pivot = _require_pivot(db, block)
    _require_if_match(pivot.version, if_match)
    reason = _clean_reason(body.reason)
    if reason is None:
        raise AppError("validation_error", 422, {"reason": "record.reason_required"})
    diff = _diff({"hour_meter_h": pivot.hour_meter_h}, {"hour_meter_h": body.value_h})
    pivot.hour_meter_h = body.value_h
    pivot.hour_meter_set_at = datetime.now(UTC)
    if not diff:
        diff = {"hour_meter_h": [_jsonable(body.value_h), _jsonable(body.value_h)]}
    _record(db, pivot, user, HOUR_METER_ENTITY, diff, reason)
    db.commit()
    db.refresh(pivot)
    return to_pivot_out(pivot)


def _may_add() -> bool:
    access = current_access()
    if access is None or access.is_owner:
        return True
    return "pivots_gensets" in access.parts and access.can_add


def speed(db: Session, block: Block, speed_pct: int) -> SpeedOut:
    """Hours per circle and pluviometry at a speed setting, from the calibration table."""
    if not 1 <= speed_pct <= 100:
        raise AppError("validation_error", 422, {"pct": "pivot.speed_pct_range"})
    pivot = _require_pivot(db, block)
    table = [(row.speed_pct, row.hours_per_circle) for row in _calibration(db, pivot)]
    hours, hours_label = calc.hours_per_circle(speed_pct, table)
    area_m2 = None if block.gross_area_ha is None else block.gross_area_ha * 10000
    mm_per_circle = None
    mm_per_h = None
    # Missing flow or area: hours are still given, mm are null, label not_enough_data.
    label = "not_enough_data"
    if pivot.flow_l_s is not None and area_m2 is not None and area_m2 > 0:
        mm_per_h = calc.pluviometry_mm_per_h(pivot.flow_l_s, area_m2)
        if hours is not None:
            mm_per_circle = calc.pluviometry_mm_per_circle(pivot.flow_l_s, hours, area_m2)
            label = hours_label
    return SpeedOut(
        speed_pct=speed_pct,
        hours_per_circle=_round(hours),
        label=label,
        mm_per_circle=_round(mm_per_circle),
        mm_per_h=_round(mm_per_h),
        can_add_to_calibration=hours_label != "calibrated" and _may_add(),
    )


def _round(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def history(db: Session, block: Block) -> list[PivotHistoryOut]:
    pivot = _load_pivot(db, block)
    if pivot is None:
        return []
    rows = db.execute(
        select(RecordVersion, AppUser)
        .join(AppUser, AppUser.id == RecordVersion.user_id)
        .where(
            RecordVersion.farm_id == block.farm_id,
            RecordVersion.entity_type.in_(_ENTITIES),
            RecordVersion.entity_id == pivot.id,
        )
        .order_by(RecordVersion.version.desc())
    ).all()
    return [
        PivotHistoryOut(
            id=row.id,
            entity_type=row.entity_type,
            version=row.version,
            changed_fields=list(row.changed_fields),
            diff=row.diff,
            reason=row.reason,
            user_id=row.user_id,
            user_name=user.name or user.email,
            changed_at=row.changed_at,
        )
        for row, user in rows
    ]
