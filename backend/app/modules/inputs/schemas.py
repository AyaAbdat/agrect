from __future__ import annotations

import enum
import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_serializer

from app.modules.inputs.models import PriceResource, StockMoveKind
from app.modules.labour.models import WorkerRole
from app.modules.operations.models import OperationType


def _parse_decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int) and not isinstance(value, bool):
        parsed = Decimal(value)
    elif isinstance(value, str):
        try:
            parsed = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError("invalid decimal") from exc
    else:
        raise ValueError("invalid decimal")
    if not parsed.is_finite():
        raise ValueError("invalid decimal")
    return parsed


def _parse_optional_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    return _parse_decimal(value)


DecimalIn = Annotated[Decimal, BeforeValidator(_parse_decimal)]
OptionalDecimal = Annotated[Decimal | None, BeforeValidator(_parse_optional_decimal)]


class ApiModel(BaseModel):
    @field_serializer("*", mode="plain")
    def _serialize_value(self, value: object) -> object:
        if isinstance(value, Decimal):
            return format(value, "f")
        if isinstance(value, enum.Enum):
            return value.value
        return value


class PriceIn(BaseModel):
    resource: PriceResource
    product_id: uuid.UUID | None = None
    valid_from: Date
    dzd_per_unit: DecimalIn
    unit: str | None = None
    note: str | None = None


class PricePatch(BaseModel):
    valid_from: Date | None = None
    dzd_per_unit: OptionalDecimal = None
    note: str | None = None
    reason: str | None = None


class PriceOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    product_id: uuid.UUID | None
    resource: PriceResource
    valid_from: Date
    dzd_per_unit: Decimal
    unit: str
    note: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class PriceListOut(ApiModel):
    prices: list[PriceOut]


class StockMoveIn(BaseModel):
    product_id: uuid.UUID
    date: Date
    qty: DecimalIn
    kind: StockMoveKind
    note: str | None = None


class StockMoveOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    product_id: uuid.UUID
    date: Date
    qty: Decimal
    kind: StockMoveKind
    operation_id: uuid.UUID | None
    pivot_log_id: uuid.UUID | None = None
    note: str | None
    created_at: datetime


class StockMoveListOut(ApiModel):
    moves: list[StockMoveOut]


class StockItemOut(ApiModel):
    product_id: uuid.UUID
    product_name: str
    unit: str
    on_hand: Decimal
    last_purchase: Date | None
    uses_this_season: Decimal
    unit_mismatch_count: int
    low: bool | None


class StockOut(ApiModel):
    items: list[StockItemOut]


class CostByOperationOut(ApiModel):
    date: Date
    type: OperationType
    dzd: Decimal


class CostByJobOut(ApiModel):
    """A finished task with hours (D-129)."""

    task_id: uuid.UUID
    date: Date
    title: str
    dzd: Decimal


class UnitMismatchOut(ApiModel):
    # The record with the line: an operation, or a pivot log (D-133).
    operation_id: uuid.UUID | None = None
    pivot_log_id: uuid.UUID | None = None
    block_id: uuid.UUID
    block_name: str
    date: Date
    product: str
    operation_unit: str
    product_unit: str


class BlockCostsOut(ApiModel):
    season: int
    # First and last day of the block's season (D-142).
    season_start: Date | None = None
    season_end: Date | None = None
    total_dzd: Decimal
    per_ha_dzd: Decimal | None
    by_source: dict[str, str]
    by_operation: list[CostByOperationOut]
    by_job: list[CostByJobOut]
    # False: a fixed cost, left out of the totals (D-129).
    labour_counted: bool
    equipment_counted: bool
    missing_prices: list[str]
    # Above 0 the total and per ha are partial: this many items have no price (D-133).
    unpriced_count: int
    unit_mismatches: list[UnitMismatchOut]
    # False: a genset cost that cannot be split between its pivots is not in this total.
    genset_counted: bool
    # The genset's running cost is estimated: a run on a shared genset has no start time (D-133).
    genset_estimated: bool


class FarmCostBlockOut(ApiModel):
    block_id: uuid.UUID
    name: str
    total_dzd: Decimal
    per_ha_dzd: Decimal | None
    by_source: dict[str, str]
    unpriced_count: int
    genset_estimated: bool


class FarmLevelCostsOut(ApiModel):
    """In the farm total, in no block: jobs done without a block, and the cost of a shared
    genset that cannot be split between its pivots (D-133)."""

    total_dzd: Decimal
    by_source: dict[str, str]
    unpriced_count: int
    genset_estimated: bool


class FarmCostsOut(ApiModel):
    season: int
    blocks: list[FarmCostBlockOut]
    without_block: FarmLevelCostsOut | None
    labour_counted: bool
    equipment_counted: bool
    total_dzd: Decimal
    per_ha_dzd: Decimal | None
    missing_prices: list[str]
    unpriced_count: int
    unit_mismatches: list[UnitMismatchOut]
    # The genset's running cost is estimated: a run on a shared genset has no start time (D-133).
    genset_estimated: bool


# --- cost settings (D-129) ---
RateAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class CostSettingsIn(BaseModel):
    count_labour: bool
    count_equipment: bool


class CostSettingsOut(ApiModel):
    count_labour: bool
    count_equipment: bool
    version: int


class MachineRateIn(BaseModel):
    # Names the money switch of the amount (D-124); fixed.
    resource: Literal["machine_h"] = "machine_h"
    machine_id: uuid.UUID
    valid_from: Date
    dzd_per_h: RateAmount


class WorkerRateIn(BaseModel):
    """Exactly one of worker_id (a person) or role (a job)."""

    resource: Literal["labour_h"] = "labour_h"
    worker_id: uuid.UUID | None = None
    role: WorkerRole | None = None
    valid_from: Date
    dzd_per_h: RateAmount


class RatePatch(BaseModel):
    resource: Literal["machine_h", "labour_h"] | None = None
    valid_from: Date | None = None
    dzd_per_h: RateAmount | None = None
    reason: str | None = Field(default=None, max_length=500)


class MachineRateOut(ApiModel):
    id: uuid.UUID
    resource: Literal["machine_h"] = "machine_h"
    machine_id: uuid.UUID
    machine_name: str
    valid_from: Date
    dzd_per_h: Decimal
    source: Literal["entered"] = "entered"
    version: int


class MachineRateListOut(ApiModel):
    rates: list[MachineRateOut]


class WorkerRateOut(ApiModel):
    id: uuid.UUID
    resource: Literal["labour_h"] = "labour_h"
    worker_id: uuid.UUID | None
    worker_name: str | None
    role: WorkerRole | None
    valid_from: Date
    dzd_per_h: Decimal
    source: Literal["entered"] = "entered"
    version: int


class WorkerRateListOut(ApiModel):
    rates: list[WorkerRateOut]
