from __future__ import annotations

import enum
import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    SerializerFunctionWrapHandler,
    field_serializer,
    model_serializer,
)

from app.core.doneby import DoneByOut
from app.modules.captures.models import CaptureCategory, CaptureKind, CaptureReviewStatus
from app.modules.operations.models import OperationType, ProductKind, ProductUnit, RateBasis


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


class ProductIn(BaseModel):
    # Only the name is needed (D-137); kind and unit can be set later on the label form.
    name: str
    kind: ProductKind = ProductKind.other
    unit: ProductUnit = ProductUnit.unit
    active_ingredient: str | None = None
    nutrient_n_pct: OptionalDecimal = None
    nutrient_p2o5_pct: OptionalDecimal = None
    nutrient_k2o_pct: OptionalDecimal = None
    density_kg_l: OptionalDecimal = None
    preharvest_interval_days: int | None = Field(default=None, ge=0)
    reentry_h: int | None = Field(default=None, ge=0)
    min_stock: OptionalDecimal = None


class ProductPatch(BaseModel):
    name: str | None = None
    kind: ProductKind | None = None
    unit: ProductUnit | None = None
    active_ingredient: str | None = None
    nutrient_n_pct: OptionalDecimal = None
    nutrient_p2o5_pct: OptionalDecimal = None
    nutrient_k2o_pct: OptionalDecimal = None
    density_kg_l: OptionalDecimal = None
    preharvest_interval_days: int | None = Field(default=None, ge=0)
    reentry_h: int | None = Field(default=None, ge=0)
    min_stock: OptionalDecimal = None
    reason: str | None = None


class ProductOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    name: str
    kind: ProductKind
    unit: ProductUnit
    active_ingredient: str | None
    nutrient_n_pct: Decimal | None
    nutrient_p2o5_pct: Decimal | None
    nutrient_k2o_pct: Decimal | None
    density_kg_l: Decimal | None
    preharvest_interval_days: int | None
    reentry_h: int | None
    min_stock: Decimal | None
    catalog_product_id: uuid.UUID | None
    # The farm's own product, not from the catalogue.
    custom: bool
    version: int
    created_at: datetime
    updated_at: datetime


class ProductListOut(ApiModel):
    products: list[ProductOut]


class OperationProductIn(BaseModel):
    product_id: uuid.UUID
    rate: DecimalIn
    rate_unit: ProductUnit
    rate_basis: RateBasis
    water_l_ha: OptionalDecimal = None


class OperationSafetyIn(BaseModel):
    preharvest_interval_days: int | None = Field(default=None, ge=0)
    reentry_h: int | None = Field(default=None, ge=0)


class OperationLabourIn(BaseModel):
    worker_ids: list[uuid.UUID] | None = None
    headcount: int | None = Field(default=None, ge=0)
    hours_each: DecimalIn


class OperationLabourWorkerOut(ApiModel):
    id: uuid.UUID
    name: str


class OperationLabourOut(ApiModel):
    workers: list[OperationLabourWorkerOut]
    headcount: int
    hours_each: Decimal
    total_hours: Decimal
    source: Literal["calculated"] = "calculated"


class OperationMachineIn(BaseModel):
    machine_id: uuid.UUID
    hours: DecimalIn
    fuel_l: OptionalDecimal = None


class OperationMachineOut(ApiModel):
    id: uuid.UUID
    name: str
    hours: Decimal
    fuel_l: Decimal | None
    work_rate_ha_h: Decimal | None
    source: Literal["calculated"] = "calculated"


class OperationIn(BaseModel):
    block_id: uuid.UUID
    valve_ids: list[uuid.UUID] = Field(default_factory=list)
    type: OperationType
    date: Date
    start_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=0)
    workers_count: int | None = Field(default=None, ge=0)
    target: str | None = None
    notes: str | None = None
    products: list[OperationProductIn] = Field(default_factory=list)
    safety: OperationSafetyIn | None = None
    labour: OperationLabourIn | None = None
    machines: list[OperationMachineIn] = Field(default_factory=list)
    done_by_worker_id: uuid.UUID | None = None


class OperationPatch(BaseModel):
    valve_ids: list[uuid.UUID] | None = None
    type: OperationType | None = None
    date: Date | None = None
    start_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=0)
    workers_count: int | None = Field(default=None, ge=0)
    target: str | None = None
    notes: str | None = None
    products: list[OperationProductIn] | None = None
    safety: OperationSafetyIn | None = None
    labour: OperationLabourIn | None = None
    machines: list[OperationMachineIn] | None = None
    done_by_worker_id: uuid.UUID | None = None
    reason: str | None = None


class OperationProductOut(ApiModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    rate: Decimal
    rate_unit: ProductUnit
    rate_basis: RateBasis
    water_l_ha: Decimal | None
    total_qty: Decimal
    total_unit: ProductUnit
    source: Literal["calculated"] = "calculated"


class OperationSafetyOut(ApiModel):
    preharvest_interval_days: int | None
    reentry_h: int | None


class OperationWarningOut(ApiModel):
    code: Literal[
        "inputs.unit_mismatch",
        "labour.worker_inactive",
        "equipment.machine_in_repair",
    ]
    product: str | None = None
    worker: str | None = None
    machine: str | None = None

    @model_serializer(mode="wrap")
    def _drop_empty(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Only the subject the code names is sent (product, worker or machine)."""
        data = handler(self)
        return {key: value for key, value in data.items() if value is not None}


class OperationOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    block_id: uuid.UUID
    valve_ids: list[uuid.UUID]
    type: OperationType
    date: Date
    start_at: datetime | None
    duration_min: int | None
    workers_count: int | None
    target: str | None
    notes: str | None
    area_ha: Decimal
    source: Literal["calculated"] = "calculated"
    products: list[OperationProductOut]
    safety: OperationSafetyOut | None
    labour: OperationLabourOut | None
    machines: list[OperationMachineOut]
    cost_dzd: Decimal | None
    warnings: list[OperationWarningOut]
    version: int
    created_at: datetime
    updated_at: datetime
    done_by: DoneByOut | None = None


class OperationListOut(ApiModel):
    operations: list[OperationOut]


class JournalKind(enum.StrEnum):
    operation = "operation"
    irrigation = "irrigation"
    harvest = "harvest"
    stage = "stage"
    capture = "capture"


class JournalItemOut(ApiModel):
    """One journal line. No display text: the client builds it from title_code and params.

    title_code: journal.title.operation, journal.title.operation_product,
    journal.title.irrigation, journal.title.harvest, journal.title.stage,
    capture.title.photo, capture.title.voice or capture.title.text (D-103).
    """

    kind: JournalKind
    date: Date
    title_code: str
    params: dict[str, str | None]
    link_id: uuid.UUID
    source: Literal["measured", "estimated", "calculated", "entered"] | None = None
    operation_type: OperationType | None = None
    cost_dzd: Decimal | None = None
    warnings: list[OperationWarningOut] = []
    capture_kind: CaptureKind | None = None
    category: CaptureCategory | None = None
    review_status: CaptureReviewStatus | None = None
    has_file: bool | None = None
    caption: str | None = None
    row: str | None = None
    position: str | None = None
    version: int | None = None


class JournalListOut(ApiModel):
    items: list[JournalItemOut]


class StageAtBrief(ApiModel):
    id: uuid.UUID
    code: str
    name: dict[str, str]


class StageAtOut(ApiModel):
    stage: StageAtBrief | None
    date: Date | None
    label: Literal["observed", "predicted"] | None


class OperationProductPreviewIn(BaseModel):
    rate: DecimalIn
    rate_basis: RateBasis
    area_ha: DecimalIn
    water_l_ha: OptionalDecimal = None
    rate_unit: ProductUnit | None = None


class OperationProductPreviewOut(ApiModel):
    total_qty: Decimal
    total_unit: ProductUnit | None = None
    source: Literal["calculated"] = "calculated"


class ReentryOut(ApiModel):
    until: datetime
    product: str
