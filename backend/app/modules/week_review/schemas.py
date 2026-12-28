from __future__ import annotations

import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Literal

from app.modules.inputs.schemas import UnitMismatchOut
from app.modules.operations.schemas import ApiModel

Source = Literal["measured", "estimated", "calculated", "entered"]
ChillStatus = Literal["calculated_unverified", "calculated"]


class Metric(ApiModel):
    """One number with its unit and source label; value and source are null without data."""

    value: Decimal | None
    unit: str | None
    source: Source | None


class WeekBlockRef(ApiModel):
    id: uuid.UUID
    name: str


class WaterOut(ApiModel):
    irrigation_mm: Metric
    irrigation_m3: Metric
    crop_water_use_mm: Metric
    rain_mm: Metric
    water_left_mm: Metric
    water_left_pct_taw: Metric
    irrigate_soon_days: Metric


class FarmWaterOut(ApiModel):
    irrigation_m3: Metric
    rain_mm: Metric


class DegreeDaysOut(ApiModel):
    gained: Metric
    base_c: Decimal | None
    upper_c: Decimal | None
    method: str | None


class ChillOut(ApiModel):
    portions: Metric
    portions_status: ChillStatus
    portions_reason: str | None
    hours: Metric


class ClimateOut(ApiModel):
    chill: ChillOut
    frost_h: Metric
    heat_h: Metric
    tmin_c: Metric
    tmax_c: Metric


class BlockClimateOut(ClimateOut):
    degree_days: DegreeDaysOut


class StageOut(ApiModel):
    code: str
    names: dict[str, str]
    date: Date
    source: Source


class StagesOut(ApiModel):
    confirmed: list[StageOut]
    next_predicted: StageOut | None


class TypeCountOut(ApiModel):
    type: str
    count: int


class ProductUsedOut(ApiModel):
    product_id: uuid.UUID
    name: str
    total: Decimal
    unit: str
    source: Source


class SafetyActiveOut(ApiModel):
    kind: Literal["phi", "reentry"]
    operation_id: uuid.UUID
    block_id: uuid.UUID
    product: str
    until: datetime | None
    clear_on: Date | None
    source: Source


class OperationsOut(ApiModel):
    count: Metric
    by_type: list[TypeCountOut]
    products: list[ProductUsedOut]
    safety_active: list[SafetyActiveOut]


class HarvestOut(ApiModel):
    kg: Metric
    kg_ha: Metric


class WorkOut(ApiModel):
    labour_h: Metric
    machine_h: Metric
    fuel_l: Metric


class CostOut(ApiModel):
    total_dzd: Metric
    by_category: dict[str, str]
    missing_prices: list[str]
    unit_mismatches: list[UnitMismatchOut]
    # False: a fixed cost, left out of the total (D-129).
    labour_counted: bool
    equipment_counted: bool
    # False: a shared genset's cost that cannot be split is not in this total (D-133).
    genset_counted: bool
    # A run on a shared genset has no start time: its running cost is estimated.
    genset_estimated: bool


class AlertsOut(ApiModel):
    raised: Metric
    resolved: Metric
    open_at_end: Metric
    raised_by_kind: dict[str, int]
    resolved_by_kind: dict[str, int]
    open_at_end_by_kind: dict[str, int]


class BlockWeekOut(ApiModel):
    block: WeekBlockRef
    water: WaterOut
    climate: BlockClimateOut
    stages: StagesOut
    operations: OperationsOut
    harvest: HarvestOut
    work: WorkOut
    cost: CostOut
    alerts: AlertsOut


class FarmWeekOut(ApiModel):
    water: FarmWaterOut
    climate: ClimateOut
    operations: OperationsOut
    harvest: HarvestOut
    work: WorkOut
    cost: CostOut
    alerts: AlertsOut


class WeekOut(ApiModel):
    week_start: Date
    week_end: Date
    blocks: list[BlockWeekOut]
    farm: FarmWeekOut


class BlockChangeOut(ApiModel):
    block_id: uuid.UUID
    values: dict[str, str | None]


class WeekChangeOut(ApiModel):
    """This week minus the week before, per number; null when either side is null."""

    blocks: list[BlockChangeOut]
    farm: dict[str, str | None]


class WeekReviewOut(WeekOut):
    previous_week: WeekOut
    change: WeekChangeOut
