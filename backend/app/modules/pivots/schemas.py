"""Request and response models for center pivots (D-127) and their costs (D-132)."""

import uuid
from datetime import date as date_type
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.core.doneby import DoneByOut
from app.modules.inputs.schemas import UnitMismatchOut
from app.modules.registry.schemas import DecimalInput, IntInput

Positive = Annotated[DecimalInput, Field(gt=0)]
NonNegative = Annotated[DecimalInput, Field(ge=0)]
Reason = Annotated[str | None, Field(default=None, max_length=500)]


class PivotIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    default_direction: Literal["forward", "reverse"] = "forward"
    flow_l_s: Positive | None = None
    nozzle_count: Annotated[IntInput, Field(ge=1)] | None = None
    nozzle_type: str | None = Field(default=None, max_length=255)
    pressure_bar: Positive | None = None
    end_gun: bool | None = None
    overhang_m: NonNegative | None = None
    fertigation_tank_l: Positive | None = None
    genset_machine_id: uuid.UUID | None = None
    reason: Reason = None


class PivotSources(BaseModel):
    flow_l_s: Literal["entered"] = "entered"
    hour_meter_h: Literal["entered", "calculated"] = "entered"


class PivotOut(BaseModel):
    id: uuid.UUID
    block_id: uuid.UUID
    name: str
    default_direction: Literal["forward", "reverse"]
    flow_l_s: Decimal | None
    hour_meter_h: Decimal | None
    hour_meter_set_at: datetime | None
    nozzle_count: int | None
    nozzle_type: str | None
    pressure_bar: Decimal | None
    end_gun: bool | None
    overhang_m: Decimal | None
    fertigation_tank_l: Decimal | None
    genset_machine_id: uuid.UUID | None
    version: int
    sources: PivotSources = Field(default_factory=PivotSources)


class CalibrationRow(BaseModel):
    speed_pct: Annotated[IntInput, Field(ge=1, le=100)]
    hours_per_circle: Positive


class CalibrationIn(BaseModel):
    rows: list[CalibrationRow] = Field(max_length=100)
    reason: Reason = None


class CalibrationOut(BaseModel):
    rows: list[CalibrationRow]
    version: int
    source: Literal["entered"] = "entered"


class HourMeterIn(BaseModel):
    value_h: NonNegative
    reason: str = Field(max_length=500)


class SpeedOut(BaseModel):
    speed_pct: int
    hours_per_circle: Decimal | None
    label: Literal["calibrated", "estimated", "not_enough_data"]
    mm_per_circle: Decimal | None
    mm_per_h: Decimal | None
    can_add_to_calibration: bool
    source: Literal["calculated"] = "calculated"


class PivotHistoryOut(BaseModel):
    id: uuid.UUID
    entity_type: str
    version: int
    changed_fields: list[str]
    diff: dict[str, list[Any]] | None
    reason: str | None
    user_id: uuid.UUID
    user_name: str | None
    changed_at: datetime


# --- Pivot logs (D-128) ---------------------------------------------------------------------

Label = Literal["calibrated", "estimated", "not_enough_data"]
CalcLabel = Literal["calculated", "not_enough_data"]


class PivotLogProductIn(BaseModel):
    product_id: uuid.UUID
    quantity: Positive
    unit: Literal["kg", "l"]


class PivotLogIn(BaseModel):
    """One run. Exactly one of hours or circles; products only on a fertigation log."""

    kind: Literal["irrigation", "fertigation"]
    date: date_type
    # Wall-clock start on the log date in the farm's time zone (not the browser's), HH:MM.
    start_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    speed_pct: Annotated[IntInput, Field(ge=1, le=100)]
    direction: Literal["forward", "reverse"]
    hours: Positive | None = None
    circles: Positive | None = None
    tank_fill_l: Positive | None = None
    notes: str | None = Field(default=None, max_length=2000)
    done_by_worker_id: uuid.UUID | None = None
    products: list[PivotLogProductIn] = Field(default_factory=list, max_length=20)


class PivotLogProductCalcOut(BaseModel):
    product_id: uuid.UUID
    product_name: str
    quantity: Decimal
    unit: Literal["kg", "l"]
    concentration_g_l: Decimal | None
    concentration_label: CalcLabel
    n_kg_ha: Decimal | None
    p2o5_kg_ha: Decimal | None
    k2o_kg_ha: Decimal | None
    nutrients_label: CalcLabel


class PivotLogNutrientsOut(BaseModel):
    area_ha: Decimal | None
    n_kg_ha: Decimal | None
    p2o5_kg_ha: Decimal | None
    k2o_kg_ha: Decimal | None
    label: CalcLabel


class PivotLogCalcOut(BaseModel):
    """What the server works out from a log: shown live while typing and stored on save."""

    entered: Literal["hours", "circles"]
    hours: Decimal | None
    circles: Decimal | None
    hours_per_circle_used: Decimal | None
    hours_label: Label
    mm_applied: Decimal | None
    mm_label: CalcLabel
    products: list[PivotLogProductCalcOut]
    nutrients: PivotLogNutrientsOut


class PivotLogOut(PivotLogCalcOut):
    id: uuid.UUID
    block_id: uuid.UUID
    pivot_id: uuid.UUID
    kind: Literal["irrigation", "fertigation"]
    date: date_type
    start_at: datetime | None
    # start_at as HH:MM in the farm's time zone.
    start_time: str | None
    speed_pct: int
    direction: Literal["forward", "reverse"]
    tank_fill_l: Decimal | None
    notes: str | None
    done_by: DoneByOut
    entered_by: uuid.UUID
    version: int
    created_at: datetime


class PivotLogListOut(BaseModel):
    logs: list[PivotLogOut]
    hour_meter_h: Decimal | None


# --- Pivot costs (D-132): amounts only in keys with "dzd" ---


class PivotCostFigures(BaseModel):
    """One pivot's costs in a period. Null figures are not enough data, never 0."""

    # By source: inputs, sprays, diesel, genset, labour, equipment, fuel, water.
    totals_dzd: dict[str, Decimal]
    total_dzd: Decimal
    per_ha_dzd: Decimal | None
    # Running costs only (diesel, genset, labour) / water applied.
    per_mm_dzd: Decimal | None
    net_area_ha: Decimal | None
    mm_applied: Decimal | None
    run_hours: Decimal | None
    diesel_l: Decimal | None
    diesel_l_h: Decimal | None
    # The genset powers other pivots too: its diesel and running cost are split by run hours.
    genset_shared: bool
    # False: they cannot be split between the pivots; not in the totals.
    genset_counted: bool
    # The genset's running cost is estimated: a run on a shared genset has no start time (D-133).
    genset_estimated: bool
    missing_prices: list[str]
    # Above 0 the figure is partial: this many items have no price (D-133). Per mm counts
    # only the running costs' items.
    unpriced_count: int
    per_mm_unpriced_count: int
    source: Literal["calculated"] = "calculated"


class PivotCostsOut(PivotCostFigures):
    block_id: uuid.UUID
    pivot_name: str
    period_from: date_type
    period_to: date_type
    labour_counted: bool
    equipment_counted: bool
    unit_mismatches: list[UnitMismatchOut]


class PivotCompareRow(PivotCostFigures):
    block_id: uuid.UUID
    block_name: str
    pivot_name: str


class PivotCompareOut(BaseModel):
    period_from: date_type
    period_to: date_type
    labour_counted: bool
    equipment_counted: bool
    pivots: list[PivotCompareRow]
