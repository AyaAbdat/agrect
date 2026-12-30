"""Week review: what happened on a farm in one Sunday–Saturday week, per block and in total.

Reads stored rows only, never fetches weather. The week asked for and the week
before are loaded in one pass and split in memory, so the query count is fixed
whatever the number of blocks. No new agronomic formula: every value is a sum,
count, minimum, maximum or end-of-week reading of values AGRECT already stores
or calculates (definitions in D-094).
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.access import current_access, visible_blocks_clause
from app.core.errors import AppError
from app.core.weeks import is_week_start, sunday_of
from app.modules.alerts.models import Alert
from app.modules.catalog.models import StageDef
from app.modules.equipment.models import MachineUse
from app.modules.farms.models import Farm
from app.modules.harvest.models import HarvestEntry
from app.modules.inputs.models import CostLine
from app.modules.inputs.operation_rates import unrated_labour
from app.modules.inputs.rates import RateBook, farm_switches
from app.modules.inputs.service import (
    PriceBook,
    add_log_costs,
    load_price_book,
    merge_missing,
    newest_first,
    scan_operations,
)
from app.modules.labour.models import LabourLog
from app.modules.operations import calc as operations_calc
from app.modules.operations.models import Operation, OperationProduct, OperationSafety
from app.modules.operations.service import operation_end, safety_product_name
from app.modules.phenology.models import (
    BlockSeason,
    PredictionLabel,
    StageObservation,
    StagePrediction,
)
from app.modules.pivots.log_costs import LogCosts, PivotAmounts, load_log_costs
from app.modules.registry.models import Block, BlockStatus
from app.modules.soilwater.calc import water_left
from app.modules.soilwater.models import (
    IrrigationEvent,
    IrrigationSource,
    WaterBalanceDaily,
    WbStatus,
)
from app.modules.tasks.models import FarmTask
from app.modules.weather.models import (
    EffectiveGddSetting,
    FarmThresholds,
    GddSetting,
    GddSettingBlock,
    WeatherDaily,
)
from app.modules.weather.service import chill_portions_status, gdd_for_row, season_start
from app.modules.week_review.schemas import (
    AlertsOut,
    BlockChangeOut,
    BlockClimateOut,
    BlockWeekOut,
    ChillOut,
    ClimateOut,
    CostOut,
    DegreeDaysOut,
    FarmWaterOut,
    FarmWeekOut,
    HarvestOut,
    Metric,
    OperationsOut,
    ProductUsedOut,
    SafetyActiveOut,
    Source,
    StageOut,
    StagesOut,
    TypeCountOut,
    WaterOut,
    WeekBlockRef,
    WeekChangeOut,
    WeekOut,
    WeekReviewOut,
    WorkOut,
)

WEEK = timedelta(days=7)
ZERO = Decimal(0)


@dataclass(frozen=True)
class _Week:
    start: date
    end: date
    begin_at: datetime  # Sunday 00:00 farm-local, as UTC
    end_at: datetime  # the next Sunday 00:00 farm-local, as UTC

    def days(self) -> list[date]:
        return [self.start + timedelta(days=offset) for offset in range(7)]

    def has(self, day: date) -> bool:
        return self.start <= day <= self.end

    def has_moment(self, moment: datetime | None) -> bool:
        return moment is not None and self.begin_at <= _aware(moment) < self.end_at


@dataclass
class _Data:
    blocks: list[Block]
    weather: dict[date, WeatherDaily]
    chill_marker: date | None
    gdd: dict[uuid.UUID, EffectiveGddSetting | None]
    balances: dict[uuid.UUID, dict[date, WaterBalanceDaily]]
    irrigation: dict[uuid.UUID, list[tuple[date, IrrigationEvent]]]
    observations: dict[uuid.UUID, list[tuple[date, StageDef]]]
    predictions: dict[uuid.UUID, list[tuple[date, StageDef]]]
    operations: list[Operation]
    safety_operations: list[Operation]
    labour_h: dict[uuid.UUID, Decimal]
    unrated_labour_ids: set[uuid.UUID]
    machine_uses: dict[uuid.UUID, list[MachineUse]]
    harvest: list[HarvestEntry]
    costs: list[CostLine]
    jobs: list[FarmTask]
    prices: PriceBook
    switches: RateBook
    # Pivot logs and gensets (D-133) of each week, by its Sunday.
    log_costs: dict[date, LogCosts]
    alerts: list[Alert]


# --- small helpers -----------------------------------------------------------


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _metric(value: Decimal | int | None, unit: str | None, source: Source) -> Metric:
    if value is None:
        return Metric(value=None, unit=unit, source=None)
    return Metric(value=Decimal(value), unit=unit, source=source)


def _sum(values: Iterable[Decimal | int | None]) -> Decimal | None:
    present = [Decimal(value) for value in values if value is not None]
    return sum(present, ZERO) if present else None


def _names(stage: StageDef) -> dict[str, str]:
    return {"fr": stage.name_fr, "ar": stage.name_ar, "en": stage.name_en}


def _week(farm: Farm, start: date) -> _Week:
    zone = ZoneInfo(farm.timezone)
    end = start + timedelta(days=6)
    return _Week(
        start=start,
        end=end,
        begin_at=datetime.combine(start, time(0), tzinfo=zone).astimezone(UTC),
        end_at=datetime.combine(end + timedelta(days=1), time(0), tzinfo=zone).astimezone(UTC),
    )


def _week_start(farm: Farm, week_start: date | None) -> date:
    if week_start is None:
        today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
        return sunday_of(today) - WEEK
    if not is_week_start(week_start):
        raise AppError("validation_error", 422, {"week_start": "week_review.not_sunday"})
    return week_start


# --- loading (one query per kind of row, never one per block) ------------------


def _gdd_settings(
    db: Session, farm: Farm, blocks: list[Block]
) -> dict[uuid.UUID, EffectiveGddSetting | None]:
    """Effective degree-day setting per block: block override, else the crop setting."""
    ids = [block.id for block in blocks]
    overrides = {
        row.block_id: row
        for row in db.scalars(
            select(GddSettingBlock).where(
                GddSettingBlock.farm_id == farm.id, GddSettingBlock.block_id.in_(ids)
            )
        ).all()
    }
    crops = {
        row.crop_id: row
        for row in db.scalars(select(GddSetting).where(GddSetting.farm_id == farm.id)).all()
    }
    found: dict[uuid.UUID, EffectiveGddSetting | None] = {}
    for block in blocks:
        override = overrides.get(block.id)
        crop = crops.get(block.crop_id) if block.crop_id is not None else None
        row = override if override is not None else crop
        found[block.id] = (
            None
            if row is None
            else EffectiveGddSetting(
                base_c=row.base_c,
                upper_c=row.upper_c,
                method=row.method,
                start_date=row.start_date,
                override=override is not None,
            )
        )
    return found


def _balances(
    db: Session, ids: list[uuid.UUID], first: date, last: date
) -> dict[uuid.UUID, dict[date, WaterBalanceDaily]]:
    found: dict[uuid.UUID, dict[date, WaterBalanceDaily]] = defaultdict(dict)
    rows = db.scalars(
        select(WaterBalanceDaily).where(
            WaterBalanceDaily.block_id.in_(ids),
            WaterBalanceDaily.date >= first,
            WaterBalanceDaily.date <= last,
        )
    ).all()
    for row in rows:
        found[row.block_id][row.date] = row
    return found


def _irrigation(
    db: Session, farm: Farm, ids: list[uuid.UUID], first: _Week, last: _Week
) -> dict[uuid.UUID, list[tuple[date, IrrigationEvent]]]:
    zone = ZoneInfo(farm.timezone)
    found: dict[uuid.UUID, list[tuple[date, IrrigationEvent]]] = defaultdict(list)
    events = db.scalars(
        select(IrrigationEvent).where(
            IrrigationEvent.farm_id == farm.id,
            IrrigationEvent.block_id.in_(ids),
            IrrigationEvent.start_at >= first.begin_at,
            IrrigationEvent.start_at < last.end_at,
        )
    ).all()
    for event in events:
        found[event.block_id].append((_aware(event.start_at).astimezone(zone).date(), event))
    return found


def _observations(
    db: Session, ids: list[uuid.UUID], first: date, last: date
) -> dict[uuid.UUID, list[tuple[date, StageDef]]]:
    rows = db.execute(
        select(BlockSeason.block_id, StageObservation.observed_on, StageDef)
        .join(BlockSeason, BlockSeason.id == StageObservation.block_season_id)
        .join(StageDef, StageDef.id == StageObservation.stage_def_id)
        .where(
            BlockSeason.block_id.in_(ids),
            StageObservation.observed_on >= first,
            StageObservation.observed_on <= last,
        )
        .order_by(StageObservation.observed_on, StageDef.sort)
    ).all()
    found: dict[uuid.UUID, list[tuple[date, StageDef]]] = defaultdict(list)
    for block_id, observed_on, stage in rows:
        found[block_id].append((observed_on, stage))
    return found


def _predictions(
    db: Session, ids: list[uuid.UUID], after: date
) -> dict[uuid.UUID, list[tuple[date, StageDef]]]:
    """Stored predictions (label predicted) dated after ``after``, earliest first."""
    rows = db.execute(
        select(BlockSeason.block_id, StagePrediction.predicted_on, StageDef)
        .join(BlockSeason, BlockSeason.id == StagePrediction.block_season_id)
        .join(StageDef, StageDef.id == StagePrediction.stage_def_id)
        .where(
            BlockSeason.block_id.in_(ids),
            StagePrediction.label == PredictionLabel.predicted,
            StagePrediction.predicted_on.is_not(None),
            StagePrediction.predicted_on > after,
        )
        .order_by(StagePrediction.predicted_on, StageDef.sort)
    ).all()
    found: dict[uuid.UUID, list[tuple[date, StageDef]]] = defaultdict(list)
    for block_id, predicted_on, stage in rows:
        found[block_id].append((predicted_on, stage))
    return found


def _operations(db: Session, ids: list[uuid.UUID], first: date, last: date) -> list[Operation]:
    return list(
        db.scalars(
            select(Operation)
            .options(selectinload(Operation.products).selectinload(OperationProduct.product))
            .where(
                Operation.block_id.in_(ids),
                Operation.date >= first,
                Operation.date <= last,
            )
            .order_by(Operation.date, Operation.id)
        ).all()
    )


def _safety_operations(db: Session, ids: list[uuid.UUID], last: date) -> list[Operation]:
    """Operations on or before ``last`` that carry a copied PHI or re-entry interval."""
    return list(
        db.scalars(
            select(Operation)
            .join(OperationSafety, OperationSafety.operation_id == Operation.id)
            .options(
                selectinload(Operation.products).selectinload(OperationProduct.product),
                selectinload(Operation.safety),
            )
            .where(
                Operation.block_id.in_(ids),
                Operation.date <= last,
                or_(
                    OperationSafety.reentry_h.is_not(None),
                    OperationSafety.preharvest_interval_days.is_not(None),
                ),
            )
        ).all()
    )


def _labour(db: Session, operation_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    if not operation_ids:
        return {}
    rows = db.execute(
        select(LabourLog.operation_id, LabourLog.total_hours).where(
            LabourLog.operation_id.in_(operation_ids)
        )
    ).all()
    return {operation_id: hours for operation_id, hours in rows}


def _machine_uses(db: Session, operation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[MachineUse]]:
    found: dict[uuid.UUID, list[MachineUse]] = defaultdict(list)
    if not operation_ids:
        return found
    for use in db.scalars(select(MachineUse).where(MachineUse.operation_id.in_(operation_ids))):
        found[use.operation_id].append(use)
    return found


def _in_blocks_or_farm(column: Any, ids: list[uuid.UUID]) -> Any:
    """Rows of these blocks, plus jobs without a block for people who see every block."""
    access = current_access()
    if access is None or access.all_blocks:
        return or_(column.in_(ids), column.is_(None))
    return column.in_(ids)


def _load(db: Session, farm: Farm, previous: _Week, current: _Week) -> _Data:
    blocks = list(
        db.scalars(
            select(Block)
            .where(
                Block.farm_id == farm.id,
                Block.status == BlockStatus.complete,
                visible_blocks_clause(Block.id),
            )
            .order_by(Block.name, Block.id)
        ).all()
    )
    ids = [block.id for block in blocks]
    first, last = previous.start, current.end
    weather = {
        row.date: row
        for row in db.scalars(
            select(WeatherDaily).where(
                WeatherDaily.farm_id == farm.id,
                WeatherDaily.date >= first,
                WeatherDaily.date <= last,
            )
        ).all()
    }
    thresholds = db.get(FarmThresholds, farm.id)
    marker = None if thresholds is None else thresholds.chill_season_start
    alerts = list(
        db.scalars(
            select(Alert).where(
                Alert.farm_id == farm.id,
                Alert.first_seen < current.end_at,
                or_(Alert.resolved_at.is_(None), Alert.resolved_at >= previous.begin_at),
            )
        ).all()
    )
    data = _Data(
        blocks=blocks,
        weather=weather,
        chill_marker=marker,
        gdd={},
        balances={},
        irrigation={},
        observations={},
        predictions={},
        operations=[],
        safety_operations=[],
        labour_h={},
        unrated_labour_ids=set(),
        machine_uses={},
        harvest=[],
        costs=[],
        jobs=[],
        prices=PriceBook([]),
        switches=farm_switches(farm),
        log_costs={},
        alerts=alerts,
    )
    if not blocks:
        return data
    data.gdd = _gdd_settings(db, farm, blocks)
    data.balances = _balances(db, ids, first, last)
    data.irrigation = _irrigation(db, farm, ids, previous, current)
    data.observations = _observations(db, ids, first, last)
    data.predictions = _predictions(db, ids, previous.end)
    data.operations = _operations(db, ids, first, last)
    data.safety_operations = _safety_operations(db, ids, last)
    operation_ids = [row.id for row in data.operations]
    data.labour_h = _labour(db, operation_ids)
    data.unrated_labour_ids = unrated_labour(db, operation_ids)
    data.machine_uses = _machine_uses(db, operation_ids)
    data.harvest = list(
        db.scalars(
            select(HarvestEntry).where(
                HarvestEntry.block_id.in_(ids),
                HarvestEntry.date >= first,
                HarvestEntry.date <= last,
            )
        ).all()
    )
    lines = db.scalars(
        select(CostLine).where(
            CostLine.farm_id == farm.id,
            _in_blocks_or_farm(CostLine.block_id, ids),
            CostLine.date >= first,
            CostLine.date <= last,
        )
    ).all()
    data.costs = [line for line in lines if data.switches.counts(line.source)]
    data.jobs = list(
        db.scalars(
            select(FarmTask).where(
                FarmTask.farm_id == farm.id,
                _in_blocks_or_farm(FarmTask.block_id, ids),
                FarmTask.job_date >= first,
                FarmTask.job_date <= last,
            )
        ).all()
    )
    data.prices = load_price_book(db, farm.id)
    data.log_costs = {
        week.start: load_log_costs(db, farm, data.prices, week.start, week.end)
        for week in (previous, current)
    }
    return data


# --- sections ------------------------------------------------------------------


def _has_water_store(row: WaterBalanceDaily) -> bool:
    return (
        row.taw_mm is not None
        and row.taw_mm > 0
        and row.depletion_mm is not None
        and row.depletion_mm >= 0
    )


def _water(data: _Data, block: Block, week: _Week) -> WaterOut:
    events = [event for day, event in data.irrigation.get(block.id, []) if week.has(day)]
    measured = bool(events) and all(event.source == IrrigationSource.measured for event in events)
    irrigation_source: Source = "measured" if measured else "calculated"
    rows = [row for day, row in data.balances.get(block.id, {}).items() if week.has(day)]
    end_row = data.balances.get(block.id, {}).get(week.end)
    left: Decimal | None = None
    left_pct: Decimal | None = None
    if end_row is not None and _has_water_store(end_row):
        left, left_pct = water_left(end_row.taw_mm, end_row.depletion_mm)
    return WaterOut(
        irrigation_mm=_metric(
            sum((event.depth_mm for event in events), ZERO), "mm", irrigation_source
        ),
        irrigation_m3=_metric(
            sum((event.volume_m3 for event in events), ZERO), "m3", irrigation_source
        ),
        crop_water_use_mm=_metric(_sum(row.etc_mm for row in rows), "mm", "calculated"),
        rain_mm=_metric(_sum(row.rain_mm for row in rows), "mm", "estimated"),
        water_left_mm=_metric(left, "mm", "calculated"),
        water_left_pct_taw=_metric(left_pct, "pct", "calculated"),
        irrigate_soon_days=_metric(
            sum(1 for row in rows if row.status == WbStatus.irrigate_soon) if rows else None,
            "days",
            "calculated",
        ),
    )


def _climate(data: _Data, week: _Week) -> ClimateOut:
    rows = [data.weather[day] for day in week.days() if day in data.weather]
    portions: Decimal | None = None
    reason: str | None = None
    marker = data.chill_marker
    in_season: list[WeatherDaily] = []
    if marker is not None:
        season = season_start(week.end, marker)
        in_season = [row for row in rows if row.date >= season]
    if in_season:
        if any(row.chill_portions is None for row in in_season):
            reason = "weather.hourly_not_available"
        else:
            portions = sum((row.chill_portions or ZERO for row in in_season), ZERO)
    tmins = [row.tmin_c for row in rows if row.tmin_c is not None]
    tmaxs = [row.tmax_c for row in rows if row.tmax_c is not None]
    return ClimateOut(
        chill=ChillOut(
            portions=_metric(portions, "portions", "calculated"),
            portions_status=chill_portions_status(),
            portions_reason=reason,
            hours=_metric(_sum(row.chill_h for row in rows), "h", "calculated"),
        ),
        frost_h=_metric(_sum(row.frost_h for row in rows), "h", "calculated"),
        heat_h=_metric(_sum(row.heat_h for row in rows), "h", "calculated"),
        tmin_c=_metric(min(tmins) if tmins else None, "degc", "estimated"),
        tmax_c=_metric(max(tmaxs) if tmaxs else None, "degc", "estimated"),
    )


def _degree_days(data: _Data, block: Block, week: _Week) -> DegreeDaysOut:
    """Degree days gained in the week, counted from the setting's start date (D-061, D-085)."""
    setting = data.gdd.get(block.id)
    if setting is None:
        return DegreeDaysOut(
            gained=_metric(None, "degc_day", "calculated"), base_c=None, upper_c=None, method=None
        )
    gained: Decimal | None = None
    if setting.start_date is not None:
        days = [day for day in week.days() if day >= setting.start_date and day in data.weather]
        gained = _sum(gdd_for_row(data.weather[day], setting) for day in days)
    return DegreeDaysOut(
        gained=_metric(gained, "degc_day", "calculated"),
        base_c=setting.base_c,
        upper_c=setting.upper_c,
        method=setting.method.value,
    )


def _stages(data: _Data, block: Block, week: _Week) -> StagesOut:
    confirmed = [
        StageOut(code=stage.code, names=_names(stage), date=on, source="entered")
        for on, stage in data.observations.get(block.id, [])
        if week.has(on)
    ]
    upcoming = [(on, stage) for on, stage in data.predictions.get(block.id, []) if on > week.end]
    nxt = None
    if upcoming:
        on, stage = upcoming[0]
        nxt = StageOut(code=stage.code, names=_names(stage), date=on, source="calculated")
    return StagesOut(confirmed=confirmed, next_predicted=nxt)


def _safety_active(operations: Iterable[Operation], week: _Week) -> list[SafetyActiveOut]:
    """PHI and re-entry still running at the end of the week (the shared D-090 boundaries)."""
    found: list[SafetyActiveOut] = []
    for row in operations:
        safety = row.safety
        if safety is None or row.date > week.end:
            continue
        until = operations_calc.reentry_until(operation_end(row), safety.reentry_h)
        if operations_calc.reentry_active(until, week.end_at):
            found.append(
                SafetyActiveOut(
                    kind="reentry",
                    operation_id=row.id,
                    block_id=row.block_id,
                    product=safety_product_name(row),
                    until=until,
                    clear_on=None,
                    source="calculated",
                )
            )
        clear_on = operations_calc.phi_clear_on(row.date, safety.preharvest_interval_days)
        if operations_calc.phi_active(clear_on, week.end):
            found.append(
                SafetyActiveOut(
                    kind="phi",
                    operation_id=row.id,
                    block_id=row.block_id,
                    product=safety_product_name(row),
                    until=None,
                    clear_on=clear_on,
                    source="calculated",
                )
            )
    found.sort(key=lambda item: (item.kind, str(item.block_id), str(item.operation_id)))
    return found


def _operations_out(
    operations: list[Operation], safety_operations: Iterable[Operation], week: _Week
) -> OperationsOut:
    types = Counter(row.type.value for row in operations)
    totals: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(lambda: ZERO)
    names: dict[uuid.UUID, str] = {}
    for row in operations:
        for line in row.products:
            totals[(line.product_id, line.total_unit.value)] += line.total_qty
            names[line.product_id] = line.product.name
    products = [
        ProductUsedOut(
            product_id=product_id,
            name=names[product_id],
            total=total,
            unit=unit,
            source="calculated",
        )
        for (product_id, unit), total in totals.items()
    ]
    products.sort(key=lambda item: (item.name, item.unit))
    return OperationsOut(
        count=_metric(len(operations), None, "entered"),
        by_type=[TypeCountOut(type=kind, count=count) for kind, count in sorted(types.items())],
        products=products,
        safety_active=_safety_active(safety_operations, week),
    )


def _work(data: _Data, operations: list[Operation], jobs: list[FarmTask]) -> WorkOut:
    """Hours of operations and of jobs (a job's hours count for its tractor and implement)."""
    job_h = [job.hours for job in jobs if job.hours is not None]
    job_machine_h = [
        job.hours
        for job in jobs
        for machine_id in (job.tractor_id, job.implement_id)
        if job.hours is not None and machine_id is not None
    ]
    uses = [use for row in operations for use in data.machine_uses.get(row.id, [])]
    return WorkOut(
        labour_h=_metric(
            sum((data.labour_h.get(row.id, ZERO) for row in operations), ZERO) + sum(job_h, ZERO),
            "h",
            "entered",
        ),
        machine_h=_metric(
            sum((use.hours for use in uses), ZERO) + sum(job_machine_h, ZERO), "h", "entered"
        ),
        fuel_l=_metric(
            sum((use.fuel_l for use in uses if use.fuel_l is not None), ZERO), "l", "entered"
        ),
    )


def _cost(
    data: _Data,
    lines: list[CostLine],
    operations: list[Operation],
    block_names: dict[uuid.UUID, str],
    jobs: list[FarmTask],
    logged: list[PivotAmounts],
) -> CostOut:
    """Cost lines plus what pivot logs and gensets cost, as on the farm and block pages (D-133)."""
    by_category: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for line in lines:
        by_category[line.source.value] += line.dzd
    for amounts in logged:
        add_log_costs(by_category, amounts)
    missing, mismatches = scan_operations(
        operations,
        data.prices,
        data.unrated_labour_ids,
        data.machine_uses,
        block_names,
        data.switches,
        jobs,
    )
    return CostOut(
        total_dzd=_metric(sum(by_category.values(), ZERO), "DZD", "calculated"),
        by_category={key: format(value, "f") for key, value in sorted(by_category.items())},
        missing_prices=merge_missing(missing, *(amounts.missing for amounts in logged)),
        unit_mismatches=newest_first(
            mismatches + [row for amounts in logged for row in amounts.mismatches]
        ),
        labour_counted=data.switches.count_labour,
        equipment_counted=data.switches.count_equipment,
        genset_counted=all(amounts.genset_counted for amounts in logged),
        genset_estimated=any(amounts.genset_estimated for amounts in logged),
    )


def _alerts(alerts: list[Alert], week: _Week) -> AlertsOut:
    """Raised (first seen) and resolved in the week; live (not yet resolved) at its end."""
    raised = Counter(row.kind for row in alerts if week.has_moment(row.first_seen))
    resolved = Counter(row.kind for row in alerts if week.has_moment(row.resolved_at))
    still_open = Counter(
        row.kind
        for row in alerts
        if _aware(row.first_seen) < week.end_at
        and (row.resolved_at is None or _aware(row.resolved_at) >= week.end_at)
    )
    return AlertsOut(
        raised=_metric(sum(raised.values()), None, "calculated"),
        resolved=_metric(sum(resolved.values()), None, "calculated"),
        open_at_end=_metric(sum(still_open.values()), None, "calculated"),
        raised_by_kind=dict(sorted(raised.items())),
        resolved_by_kind=dict(sorted(resolved.items())),
        open_at_end_by_kind=dict(sorted(still_open.items())),
    )


def _harvest(entries: list[HarvestEntry], area_ha: Decimal | None) -> HarvestOut:
    """kg in the week; kg/ha = kg ÷ net area, as the harvest summary does (null without harvest)."""
    kg = sum((entry.kg for entry in entries), ZERO)
    kg_ha = kg / area_ha if entries and area_ha is not None and area_ha > 0 else None
    return HarvestOut(
        kg=_metric(kg, "kg", "calculated"), kg_ha=_metric(kg_ha, "kg_ha", "calculated")
    )


# --- assembly --------------------------------------------------------------------


def _review(data: _Data, week: _Week) -> WeekOut:
    names = {block.id: block.name for block in data.blocks}
    operations = [row for row in data.operations if week.has(row.date)]
    harvest = [entry for entry in data.harvest if week.has(entry.date)]
    costs = [line for line in data.costs if week.has(line.date)]
    jobs = [job for job in data.jobs if job.job_date is not None and week.has(job.job_date)]
    climate = _climate(data, week)
    logs = data.log_costs.get(week.start, LogCosts())
    blocks: list[BlockWeekOut] = []
    harvested_area = ZERO
    for block in data.blocks:
        block_jobs = [job for job in jobs if job.block_id == block.id]
        block_ops = [row for row in operations if row.block_id == block.id]
        block_harvest = [entry for entry in harvest if entry.block_id == block.id]
        if block_harvest and block.net_area_ha is not None and block.net_area_ha > 0:
            harvested_area += block.net_area_ha
        blocks.append(
            BlockWeekOut(
                block=WeekBlockRef(id=block.id, name=block.name),
                water=_water(data, block, week),
                climate=BlockClimateOut(
                    chill=climate.chill,
                    frost_h=climate.frost_h,
                    heat_h=climate.heat_h,
                    tmin_c=climate.tmin_c,
                    tmax_c=climate.tmax_c,
                    degree_days=_degree_days(data, block, week),
                ),
                stages=_stages(data, block, week),
                operations=_operations_out(
                    block_ops,
                    (row for row in data.safety_operations if row.block_id == block.id),
                    week,
                ),
                harvest=_harvest(block_harvest, block.net_area_ha),
                work=_work(data, block_ops, block_jobs),
                cost=_cost(
                    data,
                    [line for line in costs if line.block_id == block.id],
                    block_ops,
                    names,
                    block_jobs,
                    [logs.blocks[block.id]] if block.id in logs.blocks else [],
                ),
                alerts=_alerts([row for row in data.alerts if row.block_id == block.id], week),
            )
        )
    farm_kg = sum((entry.kg for entry in harvest), ZERO)
    farm_rain = _sum(data.weather[day].rain_mm for day in week.days() if day in data.weather)
    farm_logs = [logs.blocks[block.id] for block in data.blocks if block.id in logs.blocks]
    access = current_access()
    if access is None or access.all_blocks:
        # A genset cost no pivot got is in the farm's total, as on the farm cost page.
        farm_logs = [replace(amounts, genset_counted=True) for amounts in farm_logs]
        farm_logs.append(logs.unsplit)
    farm = FarmWeekOut(
        water=FarmWaterOut(
            irrigation_m3=_metric(
                sum((item.water.irrigation_m3.value or ZERO for item in blocks), ZERO),
                "m3",
                "calculated",
            ),
            rain_mm=_metric(farm_rain, "mm", "estimated"),
        ),
        climate=climate,
        operations=_operations_out(operations, data.safety_operations, week),
        harvest=HarvestOut(
            kg=_metric(farm_kg, "kg", "calculated"),
            kg_ha=_metric(
                farm_kg / harvested_area if harvested_area > 0 else None, "kg_ha", "calculated"
            ),
        ),
        work=_work(data, operations, jobs),
        cost=_cost(data, costs, operations, names, jobs, farm_logs),
        alerts=_alerts(data.alerts, week),
    )
    return WeekOut(week_start=week.start, week_end=week.end, blocks=blocks, farm=farm)


def _numbers(model: BaseModel, prefix: str = "") -> dict[str, Decimal | None]:
    """Every Metric value in a section tree, keyed by its dotted path (water.rain_mm)."""
    found: dict[str, Decimal | None] = {}
    for name in type(model).model_fields:
        value = getattr(model, name)
        if isinstance(value, Metric):
            found[f"{prefix}{name}"] = value.value
        elif isinstance(value, BaseModel):
            found.update(_numbers(value, f"{prefix}{name}."))
    return found


def _change(current: BaseModel, previous: BaseModel) -> dict[str, str | None]:
    before = _numbers(previous)
    found: dict[str, str | None] = {}
    for key, value in _numbers(current).items():
        old = before.get(key)
        found[key] = None if value is None or old is None else format(value - old, "f")
    return found


def week_review(db: Session, farm: Farm, week_start: date | None) -> WeekReviewOut:
    start = _week_start(farm, week_start)
    current = _week(farm, start)
    previous = _week(farm, start - WEEK)
    data = _load(db, farm, previous, current)
    this_week = _review(data, current)
    last_week = _review(data, previous)
    before = {item.block.id: item for item in last_week.blocks}
    return WeekReviewOut(
        week_start=this_week.week_start,
        week_end=this_week.week_end,
        blocks=this_week.blocks,
        farm=this_week.farm,
        previous_week=last_week,
        change=WeekChangeOut(
            blocks=[
                BlockChangeOut(block_id=item.block.id, values=_change(item, before[item.block.id]))
                for item in this_week.blocks
            ],
            farm=_change(this_week.farm, last_week.farm),
        ),
    )
