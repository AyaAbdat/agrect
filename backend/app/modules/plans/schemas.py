import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.operations.schemas import ApiModel, OptionalDecimal

CropPlanStart = Literal["stages", "copy_last", "empty"]
AssetKind = Literal["pump", "filter", "valve", "sprayer", "water_source", "other"]


class CropPlanCreateIn(BaseModel):
    season_year: int = Field(ge=2000, le=2100)
    start: CropPlanStart = "stages"


class CropPlanWeekPatch(BaseModel):
    stage_code: str | None = Field(default=None, max_length=16)
    irrigation_mm: OptionalDecimal = None
    n_kg_ha: OptionalDecimal = None
    p_kg_ha: OptionalDecimal = None
    k_kg_ha: OptionalDecimal = None
    treatments: str | None = None
    notes: str | None = None
    reason: str | None = None


class CropPlanWeekPlanOut(ApiModel):
    stage_code: str | None
    irrigation_mm: Decimal | None
    n_kg_ha: Decimal | None
    p_kg_ha: Decimal | None
    k_kg_ha: Decimal | None
    treatments: str | None
    notes: str | None


class CropPlanWeekActualOut(ApiModel):
    irrigation_mm: Decimal | None
    n_kg_ha: Decimal | None
    p_kg_ha: Decimal | None
    k_kg_ha: Decimal | None
    treatments: list[str]
    stage_confirmed: str | None
    source: Literal["entered", "calculated"] = "calculated"


class CropPlanWeekOut(ApiModel):
    week_start: date
    plan: CropPlanWeekPlanOut
    actual: CropPlanWeekActualOut


class CropPlanOut(ApiModel):
    id: uuid.UUID
    block_id: uuid.UUID
    season_year: int
    season_start: date | None = None
    season_end: date | None = None
    target_yield_kg_ha: Decimal | None = None
    nutrient_basis: Literal["n_p2o5_k2o"] = "n_p2o5_k2o"
    weeks: list[CropPlanWeekOut]
    version: int


class ChangeOut(ApiModel):
    field: str
    old: str | None
    new: str | None


class DeviationOut(ApiModel):
    id: uuid.UUID
    date: date
    changed_at: datetime
    week_start: date | None
    item_name: str | None = None
    what_changed: list[str]
    changes: list[ChangeOut]
    reason: str
    who: str | None


class DeviationsOut(ApiModel):
    deviations: list[DeviationOut]


class WorkOrderOut(ApiModel):
    id: uuid.UUID
    status: Literal["open", "done"]


class MaintenancePlanItemOut(ApiModel):
    id: uuid.UUID
    equipment: str
    equipment_id: uuid.UUID | None
    kind: str
    task: str
    interval: str | None
    interval_h: Decimal | None
    interval_days: int | None
    last_done: date | None
    last_done_h: Decimal | None
    next_due: date | None
    next_due_h: Decimal | None
    overdue: bool
    owner: str | None
    block_id: uuid.UUID | None
    work_order: WorkOrderOut | None
    version: int
    editable: bool


class MaintenancePlanOut(ApiModel):
    items: list[MaintenancePlanItemOut]


class AssetMaintenanceIn(BaseModel):
    asset_kind: AssetKind
    asset_id: uuid.UUID | None = None
    block_id: uuid.UUID | None = None
    name: str = Field(max_length=200)
    task: str
    interval_days: int | None = Field(default=None, gt=0)
    last_done_date: date | None = None
    owner_user_id: uuid.UUID | None = None


class AssetMaintenancePatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    task: str | None = None
    interval_days: int | None = Field(default=None, gt=0)
    last_done_date: date | None = None
    owner_user_id: uuid.UUID | None = None
    block_id: uuid.UUID | None = None
    reason: str | None = None


class AssetDoneIn(BaseModel):
    done_on: date | None = None


class CropPlanPatch(BaseModel):
    target_yield_kg_ha: OptionalDecimal = None
    reason: str | None = None


class SeasonDeviationOut(ApiModel):
    week_start: date | None
    field: str
    plan: str | None
    actual: str | None
    why: str
    changed_at: datetime


class SeasonReviewOut(ApiModel):
    block_id: uuid.UUID
    season_year: int
    # First and last day of the block's season (D-142).
    season_start: date | None = None
    season_end: date | None = None
    has_plan: bool
    yield_kg_ha: Decimal | None
    target_yield_kg_ha: Decimal | None
    marketable_pct: Decimal | None
    water_m3_ha: Decimal | None
    treatments: int
    deviations: list[SeasonDeviationOut]
    next_season_plan_exists: bool
    source: Literal["calculated"] = "calculated"


class ProtocolIn(BaseModel):
    job: str = Field(max_length=200)
    rules: str
    block_id: uuid.UUID | None = None


class ProtocolPatch(BaseModel):
    job: str | None = Field(default=None, max_length=200)
    rules: str | None = None
    block_id: uuid.UUID | None = None
    reason: str | None = None


class SignoffIn(BaseModel):
    worker_id: uuid.UUID
    signed_on: date | None = None


class SignoffOut(ApiModel):
    worker_id: uuid.UUID
    worker_name: str
    signed_on: date


class ProtocolOut(ApiModel):
    id: uuid.UUID
    job: str
    rules: str
    block_id: uuid.UUID | None
    signoffs: list[SignoffOut]
    updated_at: datetime
    version: int


class ProtocolListOut(ApiModel):
    protocols: list[ProtocolOut]


IpmKind = Literal["pest", "disease"]


class IpmIn(BaseModel):
    name: str = Field(max_length=160)
    kind: IpmKind = "pest"
    recognition: str | None = None
    trigger: str | None = None
    step1: str | None = None
    step2: str | None = None
    step3: str | None = None
    beneficials: str | None = None
    product_ids: list[uuid.UUID] = Field(default_factory=list)
    budget_dzd: Decimal | None = None
    reviewed_on: date | None = None


class IpmPatch(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    kind: IpmKind | None = None
    recognition: str | None = None
    trigger: str | None = None
    step1: str | None = None
    step2: str | None = None
    step3: str | None = None
    beneficials: str | None = None
    product_ids: list[uuid.UUID] | None = None
    budget_dzd: Decimal | None = None
    reviewed_on: date | None = None
    reason: str | None = None


class IpmProductOut(ApiModel):
    product_id: uuid.UUID
    name: str
    unit: str
    on_hand: Decimal | None


class IpmTrapOut(ApiModel):
    id: uuid.UUID
    name: str
    status: str
    latest_count: int | None


class IpmEntryOut(ApiModel):
    id: uuid.UUID
    block_id: uuid.UUID
    name: str
    kind: str
    recognition: str | None
    trigger: str | None
    step1: str | None
    step2: str | None
    step3: str | None
    beneficials: str | None
    products: list[IpmProductOut]
    budget_dzd: Decimal | None
    reviewed_on: date | None
    traps: list[IpmTrapOut]
    updated_at: datetime
    version: int


class IpmListOut(ApiModel):
    entries: list[IpmEntryOut]
