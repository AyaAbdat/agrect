"""Crop plan and maintenance plan (D-105, D-106).

Plan values are always entered by the grower; this module never generates a number. Actuals come
from stored records only (irrigation events, operations, stage observations).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.seasons import FarmSeasons
from app.modules.alerts.trigger import schedule_evaluation
from app.modules.auth.models import AppUser
from app.modules.catalog.models import StageDef
from app.modules.equipment.service import farm_maintenance_all
from app.modules.farms.models import Farm
from app.modules.harvest.models import HarvestEntry, HarvestQuality
from app.modules.labour.models import Worker
from app.modules.operations.models import Operation, OperationProduct, OperationType, Product
from app.modules.phenology.models import BlockSeason, StageObservation, StagePrediction
from app.modules.plans import calc
from app.modules.plans.models import (
    AssetMaintenance,
    CropPlan,
    CropPlanWeek,
    PlanChange,
    Protocol,
    ProtocolSignoff,
)
from app.modules.plans.schemas import (
    AssetDoneIn,
    AssetMaintenanceIn,
    AssetMaintenancePatch,
    ChangeOut,
    CropPlanCreateIn,
    CropPlanOut,
    CropPlanPatch,
    CropPlanWeekActualOut,
    CropPlanWeekOut,
    CropPlanWeekPatch,
    CropPlanWeekPlanOut,
    DeviationOut,
    DeviationsOut,
    MaintenancePlanItemOut,
    MaintenancePlanOut,
    ProtocolIn,
    ProtocolListOut,
    ProtocolOut,
    ProtocolPatch,
    SeasonDeviationOut,
    SeasonReviewOut,
    SignoffIn,
    SignoffOut,
    WorkOrderOut,
)
from app.modules.registry.models import Block
from app.modules.soilwater.models import IrrigationEvent

_WEEK_FIELDS = (
    "stage_code",
    "irrigation_mm",
    "n_kg_ha",
    "p_kg_ha",
    "k_kg_ha",
    "treatments",
    "notes",
)
_NUMBER_FIELDS = ("irrigation_mm", "n_kg_ha", "p_kg_ha", "k_kg_ha")
_ASSET_FIELDS = ("name", "task", "interval_days", "last_done_date", "owner_user_id", "block_id")
# Operation types whose products are listed as "treatments" (crop protection and growth regulation).
_TREATMENT_TYPES = (
    OperationType.crop_protection_spray,
    OperationType.herbicide,
    OperationType.growth_regulator,
    OperationType.foliar_application,
)


# --- shared ----------------------------------------------------------------


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _farm_today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _clean_reason(reason: str | None, field_code: str) -> str:
    if reason is None or reason.strip() == "":
        raise AppError("validation_error", 422, {"reason": field_code})
    return reason.strip()


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _who(user: AppUser | None) -> str | None:
    if user is None:
        return None
    return user.name if user.name else user.email


# --- crop plan ---------------------------------------------------------------


def _plan_or_404(db: Session, block: Block, season_year: int) -> CropPlan:
    plan = db.scalar(
        select(CropPlan).where(CropPlan.block_id == block.id, CropPlan.season_year == season_year)
    )
    if plan is None:
        raise AppError("crop_plan.not_found", 404)
    return plan


def _season(db: Session, block: Block, season_year: int) -> BlockSeason | None:
    return db.scalar(
        select(BlockSeason).where(BlockSeason.block_id == block.id, BlockSeason.year == season_year)
    )


def _stage_marks(db: Session, season: BlockSeason | None) -> list[tuple[date, str]]:
    """(date, stage code) for confirmed stages, then predicted ones for stages not yet seen."""
    if season is None:
        return []
    observed = db.execute(
        select(StageObservation.observed_on, StageDef.code, StageDef.id)
        .join(StageDef, StageDef.id == StageObservation.stage_def_id)
        .where(StageObservation.block_season_id == season.id)
    ).all()
    seen = {row.id for row in observed}
    predicted = db.execute(
        select(StagePrediction.predicted_on, StageDef.code, StageDef.id)
        .join(StageDef, StageDef.id == StagePrediction.stage_def_id)
        .where(
            StagePrediction.block_season_id == season.id,
            StagePrediction.predicted_on.is_not(None),
        )
    ).all()
    marks = [(row.observed_on, row.code) for row in observed]
    marks += [(row.predicted_on, row.code) for row in predicted if row.id not in seen]
    return sorted(marks)


def create_crop_plan(
    db: Session, block: Block, user: AppUser, body: CropPlanCreateIn
) -> CropPlanOut:
    exists = db.scalar(
        select(CropPlan.id).where(
            CropPlan.block_id == block.id, CropPlan.season_year == body.season_year
        )
    )
    if exists is not None:
        raise AppError("crop_plan.already_exists", 409)
    season = _season(db, block, body.season_year)
    # The plan covers the block's season (D-142): from its start (or the season's
    # recorded start date, when one is set inside it) to its last day.
    first_day, last_day = _season_window(db, block, body.season_year)
    start = season.start_date if season is not None and season.start_date else None
    if start is None or not first_day <= start <= last_day:
        start = first_day
    plan = CropPlan(farm_id=block.farm_id, block_id=block.id, season_year=body.season_year)
    if body.start == "copy_last":
        last = db.scalar(
            select(CropPlan).where(
                CropPlan.block_id == block.id, CropPlan.season_year == body.season_year - 1
            )
        )
        if last is None:
            raise AppError("crop_plan.no_last_season", 422)
        taken: set[date] = set()
        season_rows = set(calc.season_weeks(first_day, last_day))
        for old in last.weeks:
            target = calc.same_week_next_season(old.week_start)
            if target in taken or target not in season_rows:
                continue
            taken.add(target)
            plan.weeks.append(
                CropPlanWeek(
                    week_start=target,
                    **{field: getattr(old, field) for field in _WEEK_FIELDS},
                )
            )
    else:
        if body.start == "stages" and block.crop_id is None:
            raise AppError("crop_plan.no_crop", 422)
        codes: dict[date, str] = {}
        if body.start == "stages":
            for on, code in _stage_marks(db, season):
                codes[calc.monday_of(on)] = code
        for week in calc.season_weeks(start, last_day):
            plan.weeks.append(CropPlanWeek(week_start=week, stage_code=codes.get(week)))
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _plan_out(db, block, plan)


def _season_window(db: Session, block: Block, season_year: int) -> tuple[date, date]:
    farm = db.get(Farm, block.farm_id)
    if farm is None:
        return date(season_year, 1, 1), date(season_year, 12, 31)
    return FarmSeasons.load(db, farm).block_bounds(block, season_year)


def get_crop_plan(db: Session, block: Block, season_year: int) -> CropPlanOut:
    return _plan_out(db, block, _plan_or_404(db, block, season_year))


def _actuals(
    db: Session, block: Block, weeks: list[date], season_year: int
) -> dict[date, CropPlanWeekActualOut]:
    if not weeks:
        return {}
    first, end = weeks[0], weeks[-1] + timedelta(days=6)
    farm = db.get(Farm, block.farm_id)
    tz = ZoneInfo(farm.timezone if farm is not None else "UTC")
    irrigation: dict[date, Decimal] = defaultdict(Decimal)
    events = db.execute(
        select(IrrigationEvent.start_at, IrrigationEvent.depth_mm).where(
            IrrigationEvent.block_id == block.id,
            IrrigationEvent.start_at
            >= datetime.combine(first, datetime.min.time(), tz) - timedelta(days=1),
            IrrigationEvent.start_at
            < datetime.combine(end, datetime.min.time(), tz) + timedelta(days=2),
        )
    ).all()
    for start_at, depth in events:
        local = start_at.astimezone(tz).date()
        if first <= local <= end:
            irrigation[calc.monday_of(local)] += depth
    nutrients: dict[date, dict[str, Decimal | None]] = defaultdict(
        lambda: {"n": None, "p": None, "k": None}
    )
    treatments: dict[date, list[str]] = defaultdict(list)
    lines = db.execute(
        select(
            Operation.date,
            Operation.type,
            Operation.area_ha,
            OperationProduct.total_qty,
            OperationProduct.total_unit,
            Product.name,
            Product.nutrient_n_pct,
            Product.nutrient_p2o5_pct,
            Product.nutrient_k2o_pct,
            Product.density_kg_l,
        )
        .join(OperationProduct, OperationProduct.operation_id == Operation.id)
        .join(Product, Product.id == OperationProduct.product_id)
        .where(Operation.block_id == block.id, Operation.date >= first, Operation.date <= end)
        .order_by(Operation.date, Operation.id, OperationProduct.id)
    ).all()
    for row in lines:
        week = calc.monday_of(row.date)
        unit = row.total_unit.value if hasattr(row.total_unit, "value") else str(row.total_unit)
        bucket = nutrients[week]
        for key, pct in (
            ("n", row.nutrient_n_pct),
            ("p", row.nutrient_p2o5_pct),
            ("k", row.nutrient_k2o_pct),
        ):
            value = calc.line_nutrient_kg_ha(
                row.total_qty, unit, row.area_ha, pct, row.density_kg_l
            )
            bucket[key] = calc.add_optional(bucket[key], value)
        if row.type in _TREATMENT_TYPES and row.name not in treatments[week]:
            treatments[week].append(row.name)
    stages: dict[date, str] = {}
    season = _season(db, block, season_year)
    if season is not None:
        for observed_on, code in db.execute(
            select(StageObservation.observed_on, StageDef.code)
            .join(StageDef, StageDef.id == StageObservation.stage_def_id)
            .where(StageObservation.block_season_id == season.id)
            .order_by(StageObservation.observed_on)
        ).all():
            stages[calc.monday_of(observed_on)] = code
    out: dict[date, CropPlanWeekActualOut] = {}
    for week in weeks:
        bucket = nutrients.get(week, {"n": None, "p": None, "k": None})
        out[week] = CropPlanWeekActualOut(
            irrigation_mm=irrigation.get(week),
            n_kg_ha=bucket["n"],
            p_kg_ha=bucket["p"],
            k_kg_ha=bucket["k"],
            treatments=treatments.get(week, []),
            stage_confirmed=stages.get(week),
        )
    return out


def _plan_out(db: Session, block: Block, plan: CropPlan) -> CropPlanOut:
    weeks = [row.week_start for row in plan.weeks]
    actuals = _actuals(db, block, weeks, plan.season_year)
    season_start, season_end = _season_window(db, block, plan.season_year)
    return CropPlanOut(
        id=plan.id,
        block_id=plan.block_id,
        season_year=plan.season_year,
        season_start=season_start,
        season_end=season_end,
        target_yield_kg_ha=plan.target_yield_kg_ha,
        version=plan.version,
        weeks=[
            CropPlanWeekOut(
                week_start=row.week_start,
                plan=CropPlanWeekPlanOut(**{field: getattr(row, field) for field in _WEEK_FIELDS}),
                actual=actuals[row.week_start],
            )
            for row in plan.weeks
        ],
    )


def update_crop_plan_week(
    db: Session,
    block: Block,
    user: AppUser,
    season_year: int | None,
    week_start: date,
    body: CropPlanWeekPatch,
    if_match: str | None,
) -> CropPlanOut:
    if season_year is not None:
        plan = _plan_or_404(db, block, season_year)
    else:
        # The plan whose rows include this week; the later season wins if two overlap.
        plan = db.scalar(
            select(CropPlan)
            .join(CropPlanWeek, CropPlanWeek.plan_id == CropPlan.id)
            .where(CropPlan.block_id == block.id, CropPlanWeek.week_start == week_start)
            .order_by(CropPlan.season_year.desc())
            .limit(1)
        )
        if plan is None:
            raise AppError("crop_plan.week_not_found", 404)
    _require_if_match(plan.version, if_match)
    reason = _clean_reason(body.reason, "crop_plan.reason_required")
    row = next((week for week in plan.weeks if week.week_start == week_start), None)
    if row is None:
        raise AppError("crop_plan.week_not_found", 404)
    errors = {
        field: "crop_plan.invalid_number"
        for field in _NUMBER_FIELDS
        if field in body.model_fields_set
        and getattr(body, field) is not None
        and (not getattr(body, field).is_finite() or getattr(body, field) < 0)
    }
    if errors:
        raise AppError("validation_error", 422, errors)
    now = datetime.now(UTC)
    changed = False
    for field in _WEEK_FIELDS:
        if field not in body.model_fields_set:
            continue
        new = getattr(body, field)
        if isinstance(new, str):
            new = new.strip() or None
        old = getattr(row, field)
        if old == new:
            continue
        setattr(row, field, new)
        changed = True
        db.add(
            PlanChange(
                farm_id=plan.farm_id,
                plan_kind="crop",
                plan_id=plan.id,
                block_id=block.id,
                week_start=week_start,
                field=field,
                old_value=_text(old),
                new_value=_text(new),
                reason=reason,
                user_id=user.id,
                changed_at=now,
            )
        )
    if changed:
        plan.version += 1
        plan.updated_at = now
    db.commit()
    db.refresh(plan)
    return _plan_out(db, block, plan)


def _deviations(db: Session, rows: list[PlanChange], names: dict[uuid.UUID, str]) -> DeviationsOut:
    users = (
        {
            user.id: user
            for user in db.scalars(
                select(AppUser).where(AppUser.id.in_({row.user_id for row in rows}))
            ).all()
        }
        if rows
        else {}
    )
    groups: dict[tuple[object, ...], list[PlanChange]] = {}
    for row in rows:
        key = (row.plan_id, row.week_start, row.changed_at, row.user_id, row.reason)
        groups.setdefault(key, []).append(row)
    items = [
        DeviationOut(
            id=changes[0].id,
            date=changes[0].changed_at.date(),
            changed_at=changes[0].changed_at,
            week_start=changes[0].week_start,
            item_name=names.get(changes[0].plan_id),
            what_changed=[change.field for change in changes],
            changes=[
                ChangeOut(field=change.field, old=change.old_value, new=change.new_value)
                for change in changes
            ],
            reason=changes[0].reason,
            who=_who(users.get(changes[0].user_id)),
        )
        for changes in groups.values()
    ]
    items.sort(key=lambda item: item.changed_at, reverse=True)
    return DeviationsOut(deviations=items)


def crop_plan_deviations(db: Session, block: Block, season_year: int) -> DeviationsOut:
    plan = db.scalar(
        select(CropPlan).where(CropPlan.block_id == block.id, CropPlan.season_year == season_year)
    )
    if plan is None:
        return DeviationsOut(deviations=[])
    rows = list(
        db.scalars(
            select(PlanChange)
            .where(PlanChange.plan_kind == "crop", PlanChange.plan_id == plan.id)
            .order_by(PlanChange.changed_at, PlanChange.field)
        ).all()
    )
    return _deviations(db, rows, {})


# --- maintenance plan -------------------------------------------------------


def _interval_text(interval_h: Decimal | None, interval_days: int | None) -> str | None:
    parts = []
    if interval_h is not None:
        parts.append(f"{format(interval_h.normalize(), 'f')} h")
    if interval_days is not None:
        parts.append(f"{interval_days} d")
    return " · ".join(parts) if parts else None


def _asset_due(row: AssetMaintenance, today: date) -> tuple[date | None, bool, bool]:
    """(next due date, due, overdue) for a day-interval item: next = last done + interval."""
    if row.interval_days is None or row.last_done_date is None:
        return None, False, False
    next_due = row.last_done_date + timedelta(days=row.interval_days)
    return next_due, today >= next_due, today > next_due


def asset_items_due(db: Session, farm: Farm) -> list[tuple[AssetMaintenance, date | None, bool]]:
    """Asset maintenance items that are due: (row, next due date, overdue). Used by the alerts."""
    today = _farm_today(farm)
    out = []
    for row in db.scalars(
        select(AssetMaintenance).where(AssetMaintenance.farm_id == farm.id)
    ).all():
        next_due, due, overdue = _asset_due(row, today)
        if due:
            out.append((row, next_due, overdue))
    return out


def maintenance_plan(db: Session, farm: Farm, block_id: uuid.UUID | None) -> MaintenancePlanOut:
    today = _farm_today(farm)
    items: list[MaintenancePlanItemOut] = []
    for task in farm_maintenance_all(db, farm).items:
        due = task.due
        is_due = due.due_by_hours or due.due_by_date
        items.append(
            MaintenancePlanItemOut(
                id=task.id,
                equipment=task.machine.name,
                equipment_id=task.machine.id,
                kind="machine",
                task=task.task,
                interval=_interval_text(task.interval_h, task.interval_days),
                interval_h=task.interval_h,
                interval_days=task.interval_days,
                last_done=task.last_done_date,
                last_done_h=task.last_done_h,
                next_due=due.next_due_date,
                next_due_h=due.next_due_h,
                overdue=due.overdue,
                owner=None,
                block_id=None,
                work_order=WorkOrderOut(id=task.id, status="open") if is_due else None,
                version=task.version,
                editable=False,
            )
        )
    stmt = select(AssetMaintenance).where(AssetMaintenance.farm_id == farm.id)
    if block_id is not None:
        stmt = stmt.where(
            (AssetMaintenance.block_id == block_id) | (AssetMaintenance.block_id.is_(None))
        )
    rows = db.scalars(stmt.order_by(AssetMaintenance.name, AssetMaintenance.id)).all()
    owners = (
        {
            user.id: user
            for user in db.scalars(
                select(AppUser).where(
                    AppUser.id.in_({row.owner_user_id for row in rows if row.owner_user_id})
                )
            ).all()
        }
        if rows
        else {}
    )
    for row in rows:
        next_due, due, overdue = _asset_due(row, today)
        items.append(
            MaintenancePlanItemOut(
                id=row.id,
                equipment=row.name,
                equipment_id=row.asset_id,
                kind=row.asset_kind,
                task=row.task,
                interval=_interval_text(None, row.interval_days),
                interval_h=None,
                interval_days=row.interval_days,
                last_done=row.last_done_date,
                last_done_h=None,
                next_due=next_due,
                next_due_h=None,
                overdue=overdue,
                owner=_who(owners.get(row.owner_user_id)) if row.owner_user_id else None,
                block_id=row.block_id,
                work_order=WorkOrderOut(id=row.id, status="open") if due else None,
                version=row.version,
                editable=True,
            )
        )
    return MaintenancePlanOut(items=items)


def _asset_or_404(db: Session, farm: Farm, item_id: uuid.UUID) -> AssetMaintenance:
    row = db.get(AssetMaintenance, item_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("maintenance_item.not_found", 404)
    return row


def _check_refs(
    db: Session, farm: Farm, block_id: uuid.UUID | None, owner: uuid.UUID | None
) -> None:
    if block_id is not None:
        block = db.get(Block, block_id)
        if block is None or block.farm_id != farm.id:
            raise AppError("block.not_found", 404)
    if owner is not None and owner != farm.owner_user_id:
        raise AppError("validation_error", 422, {"owner_user_id": "maintenance_item.owner_unknown"})


def _clean_text(value: str | None, field: str) -> str:
    if value is None or value.strip() == "":
        raise AppError("validation_error", 422, {field: f"maintenance_item.{field}_required"})
    return value.strip()


def _single_item(db: Session, farm: Farm, row: AssetMaintenance) -> MaintenancePlanItemOut:
    return next(item for item in maintenance_plan(db, farm, None).items if item.id == row.id)


def create_asset_item(
    db: Session, farm: Farm, user: AppUser, body: AssetMaintenanceIn
) -> MaintenancePlanItemOut:
    _check_refs(db, farm, body.block_id, body.owner_user_id)
    row = AssetMaintenance(
        farm_id=farm.id,
        block_id=body.block_id,
        asset_kind=body.asset_kind,
        asset_id=body.asset_id,
        name=_clean_text(body.name, "name"),
        task=_clean_text(body.task, "task"),
        interval_days=body.interval_days,
        last_done_date=body.last_done_date,
        owner_user_id=body.owner_user_id,
    )
    db.add(row)
    db.flush()
    schedule_evaluation(db, farm.id, "maintenance")
    db.commit()
    return _single_item(db, farm, row)


def update_asset_item(
    db: Session,
    farm: Farm,
    user: AppUser,
    item_id: uuid.UUID,
    body: AssetMaintenancePatch,
    if_match: str | None,
) -> MaintenancePlanItemOut:
    row = _asset_or_404(db, farm, item_id)
    _require_if_match(row.version, if_match)
    reason = _clean_reason(body.reason, "maintenance_item.reason_required")
    if "block_id" in body.model_fields_set or "owner_user_id" in body.model_fields_set:
        _check_refs(db, farm, body.block_id, body.owner_user_id)
    now = datetime.now(UTC)
    changed = False
    for field in _ASSET_FIELDS:
        if field not in body.model_fields_set:
            continue
        new = getattr(body, field)
        if field in ("name", "task"):
            new = _clean_text(new, field)
        old = getattr(row, field)
        if old == new:
            continue
        setattr(row, field, new)
        changed = True
        db.add(
            PlanChange(
                farm_id=farm.id,
                plan_kind="maintenance",
                plan_id=row.id,
                block_id=row.block_id,
                field=field,
                old_value=_text(old),
                new_value=_text(new),
                reason=reason,
                user_id=user.id,
                changed_at=now,
            )
        )
    if changed:
        row.version += 1
        row.updated_at = now
        schedule_evaluation(db, farm.id, "maintenance")
    db.commit()
    return _single_item(db, farm, row)


def complete_asset_item(
    db: Session,
    farm: Farm,
    user: AppUser,
    item_id: uuid.UUID,
    body: AssetDoneIn,
    if_match: str | None,
) -> MaintenancePlanItemOut:
    """Close the work order: last done = the date given (default today, farm-local)."""
    row = _asset_or_404(db, farm, item_id)
    _require_if_match(row.version, if_match)
    today = _farm_today(farm)
    done_on = body.done_on or today
    if done_on > today:
        raise AppError("validation_error", 422, {"done_on": "maintenance_item.date_in_future"})
    row.last_done_date = done_on
    row.version += 1
    row.updated_at = datetime.now(UTC)
    schedule_evaluation(db, farm.id, "maintenance")
    db.commit()
    return _single_item(db, farm, row)


def delete_asset_item(db: Session, farm: Farm, item_id: uuid.UUID, if_match: str | None) -> None:
    row = _asset_or_404(db, farm, item_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    schedule_evaluation(db, farm.id, "maintenance")
    db.commit()


def maintenance_deviations(db: Session, farm: Farm, block_id: uuid.UUID | None) -> DeviationsOut:
    stmt = select(PlanChange).where(
        PlanChange.farm_id == farm.id, PlanChange.plan_kind == "maintenance"
    )
    if block_id is not None:
        stmt = stmt.where((PlanChange.block_id == block_id) | (PlanChange.block_id.is_(None)))
    rows = list(db.scalars(stmt.order_by(PlanChange.changed_at, PlanChange.field)).all())
    names = (
        {
            row.id: row.name
            for row in db.scalars(
                select(AssetMaintenance).where(
                    AssetMaintenance.id.in_({change.plan_id for change in rows})
                )
            ).all()
        }
        if rows
        else {}
    )
    return _deviations(db, rows, names)


# --- target yield, season review ---------------------------------------------


def update_crop_plan(
    db: Session,
    block: Block,
    user: AppUser,
    season_year: int,
    body: CropPlanPatch,
    if_match: str | None,
) -> CropPlanOut:
    plan = _plan_or_404(db, block, season_year)
    _require_if_match(plan.version, if_match)
    reason = _clean_reason(body.reason, "crop_plan.reason_required")
    value = body.target_yield_kg_ha
    if value is not None and (not value.is_finite() or value < 0):
        raise AppError("validation_error", 422, {"target_yield_kg_ha": "crop_plan.invalid_number"})
    if "target_yield_kg_ha" in body.model_fields_set and plan.target_yield_kg_ha != value:
        now = datetime.now(UTC)
        db.add(
            PlanChange(
                farm_id=plan.farm_id,
                plan_kind="crop",
                plan_id=plan.id,
                block_id=block.id,
                field="target_yield_kg_ha",
                old_value=_text(plan.target_yield_kg_ha),
                new_value=_text(value),
                reason=reason,
                user_id=user.id,
                changed_at=now,
            )
        )
        plan.target_yield_kg_ha = value
        plan.version += 1
        plan.updated_at = now
    db.commit()
    db.refresh(plan)
    return _plan_out(db, block, plan)


def season_review(db: Session, block: Block, season_year: int) -> SeasonReviewOut:
    """Season totals for one block, from stored records only (D-112)."""
    start, end = _season_window(db, block, season_year)
    plan = db.scalar(
        select(CropPlan).where(CropPlan.block_id == block.id, CropPlan.season_year == season_year)
    )
    entries = db.execute(
        select(HarvestEntry.kg, HarvestQuality.waste_pct)
        .outerjoin(HarvestQuality, HarvestQuality.harvest_entry_id == HarvestEntry.id)
        .where(
            HarvestEntry.block_id == block.id,
            HarvestEntry.date >= start,
            HarvestEntry.date <= end,
        )
    ).all()
    total_kg = sum((kg for kg, _ in entries), Decimal(0))
    area = block.net_area_ha
    yield_kg_ha = calc_ratio(total_kg if entries else None, area)
    graded = [(kg, waste) for kg, waste in entries if waste is not None]
    graded_kg = sum((kg for kg, _ in graded), Decimal(0))
    marketable = (
        sum((kg * (Decimal(100) - waste) for kg, waste in graded), Decimal(0)) / graded_kg
        if graded_kg > 0
        else None
    )
    farm = db.get(Farm, block.farm_id)
    tz = ZoneInfo(farm.timezone if farm is not None else "UTC")
    volumes = db.scalars(
        select(IrrigationEvent.volume_m3).where(
            IrrigationEvent.block_id == block.id,
            IrrigationEvent.start_at >= datetime.combine(start, datetime.min.time(), tz),
            IrrigationEvent.start_at
            < datetime.combine(end + timedelta(days=1), datetime.min.time(), tz),
        )
    ).all()
    water = calc_ratio(sum(volumes, Decimal(0)) if volumes else None, area)
    treatments = len(
        db.scalars(
            select(Operation.id).where(
                Operation.block_id == block.id,
                Operation.type.in_(_TREATMENT_TYPES),
                Operation.date >= start,
                Operation.date <= end,
            )
        ).all()
    )
    deviations: list[SeasonDeviationOut] = []
    if plan is not None:
        for change in db.scalars(
            select(PlanChange)
            .where(PlanChange.plan_kind == "crop", PlanChange.plan_id == plan.id)
            .order_by(PlanChange.changed_at, PlanChange.field)
        ).all():
            deviations.append(
                SeasonDeviationOut(
                    week_start=change.week_start,
                    field=change.field,
                    plan=change.old_value,
                    actual=change.new_value,
                    why=change.reason,
                    changed_at=change.changed_at,
                )
            )
    next_exists = (
        db.scalar(
            select(CropPlan.id).where(
                CropPlan.block_id == block.id, CropPlan.season_year == season_year + 1
            )
        )
        is not None
    )
    return SeasonReviewOut(
        block_id=block.id,
        season_year=season_year,
        season_start=start,
        season_end=end,
        has_plan=plan is not None,
        yield_kg_ha=yield_kg_ha,
        target_yield_kg_ha=plan.target_yield_kg_ha if plan is not None else None,
        marketable_pct=marketable,
        water_m3_ha=water,
        treatments=treatments,
        deviations=deviations,
        next_season_plan_exists=next_exists,
    )


def calc_ratio(total: Decimal | None, area_ha: Decimal | None) -> Decimal | None:
    """Per-hectare value: total ÷ net area; None without a total or a positive area."""
    if total is None or area_ha is None or area_ha <= 0:
        return None
    return total / area_ha


# --- protocols -----------------------------------------------------------------


def _protocol_outs(db: Session, rows: list[Protocol]) -> list[ProtocolOut]:
    ids = [row.id for row in rows]
    signoffs: dict[uuid.UUID, list[SignoffOut]] = defaultdict(list)
    if ids:
        for protocol_id, worker_id, name, signed_on in db.execute(
            select(
                ProtocolSignoff.protocol_id,
                ProtocolSignoff.worker_id,
                Worker.name,
                ProtocolSignoff.signed_on,
            )
            .join(Worker, Worker.id == ProtocolSignoff.worker_id)
            .where(ProtocolSignoff.protocol_id.in_(ids))
            .order_by(Worker.name)
        ).all():
            signoffs[protocol_id].append(
                SignoffOut(worker_id=worker_id, worker_name=name, signed_on=signed_on)
            )
    return [
        ProtocolOut(
            id=row.id,
            job=row.job,
            rules=row.rules,
            block_id=row.block_id,
            signoffs=signoffs.get(row.id, []),
            updated_at=row.updated_at,
            version=row.version,
        )
        for row in rows
    ]


def list_protocols(db: Session, farm: Farm, block_id: uuid.UUID | None) -> ProtocolListOut:
    stmt = select(Protocol).where(Protocol.farm_id == farm.id)
    if block_id is not None:
        stmt = stmt.where((Protocol.block_id == block_id) | (Protocol.block_id.is_(None)))
    rows = list(db.scalars(stmt.order_by(Protocol.job, Protocol.id)).all())
    return ProtocolListOut(protocols=_protocol_outs(db, rows))


def _protocol_or_404(db: Session, farm: Farm, protocol_id: uuid.UUID) -> Protocol:
    row = db.get(Protocol, protocol_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("protocol.not_found", 404)
    return row


def create_protocol(db: Session, farm: Farm, body: ProtocolIn) -> ProtocolOut:
    _check_refs(db, farm, body.block_id, None)
    job = body.job.strip()
    rules = body.rules.strip()
    errors = {}
    if not job:
        errors["job"] = "protocol.job_required"
    if not rules:
        errors["rules"] = "protocol.rules_required"
    if errors:
        raise AppError("validation_error", 422, errors)
    row = Protocol(farm_id=farm.id, block_id=body.block_id, job=job, rules=rules)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _protocol_outs(db, [row])[0]


def update_protocol(
    db: Session,
    farm: Farm,
    user: AppUser,
    protocol_id: uuid.UUID,
    body: ProtocolPatch,
    if_match: str | None,
) -> ProtocolOut:
    """Edits need a reason; changing the rules clears the sign-offs (staff must read them again)."""
    row = _protocol_or_404(db, farm, protocol_id)
    _require_if_match(row.version, if_match)
    reason = _clean_reason(body.reason, "protocol.reason_required")
    if "block_id" in body.model_fields_set:
        _check_refs(db, farm, body.block_id, None)
    now = datetime.now(UTC)
    changed = False
    for field in ("job", "rules", "block_id"):
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise AppError("validation_error", 422, {field: f"protocol.{field}_required"})
        old = getattr(row, field)
        if old == value:
            continue
        setattr(row, field, value)
        changed = True
        db.add(
            PlanChange(
                farm_id=farm.id,
                plan_kind="protocol",
                plan_id=row.id,
                block_id=row.block_id,
                field=field,
                old_value=_text(old),
                new_value=_text(value),
                reason=reason,
                user_id=user.id,
                changed_at=now,
            )
        )
        if field == "rules":
            for signoff in db.scalars(
                select(ProtocolSignoff).where(ProtocolSignoff.protocol_id == row.id)
            ).all():
                db.delete(signoff)
    if changed:
        row.version += 1
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return _protocol_outs(db, [row])[0]


def sign_protocol(db: Session, farm: Farm, protocol_id: uuid.UUID, body: SignoffIn) -> ProtocolOut:
    row = _protocol_or_404(db, farm, protocol_id)
    worker = db.get(Worker, body.worker_id)
    if worker is None or worker.farm_id != farm.id:
        raise AppError("worker.not_found", 404)
    today = _farm_today(farm)
    signed_on = body.signed_on or today
    if signed_on > today:
        raise AppError("validation_error", 422, {"signed_on": "protocol.date_in_future"})
    existing = db.scalar(
        select(ProtocolSignoff).where(
            ProtocolSignoff.protocol_id == row.id, ProtocolSignoff.worker_id == worker.id
        )
    )
    if existing is None:
        db.add(ProtocolSignoff(protocol_id=row.id, worker_id=worker.id, signed_on=signed_on))
    else:
        existing.signed_on = signed_on
    db.commit()
    return _protocol_outs(db, [row])[0]


def delete_protocol(db: Session, farm: Farm, protocol_id: uuid.UUID, if_match: str | None) -> None:
    row = _protocol_or_404(db, farm, protocol_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()


def protocol_deviations(db: Session, farm: Farm) -> DeviationsOut:
    rows = list(
        db.scalars(
            select(PlanChange)
            .where(PlanChange.farm_id == farm.id, PlanChange.plan_kind == "protocol")
            .order_by(PlanChange.changed_at, PlanChange.field)
        ).all()
    )
    names = (
        {
            row.id: row.job
            for row in db.scalars(
                select(Protocol).where(Protocol.id.in_({change.plan_id for change in rows}))
            ).all()
        }
        if rows
        else {}
    )
    return _deviations(db, rows, names)
