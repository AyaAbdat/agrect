import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from app.modules.operations.schemas import ApiModel

RecordStatus = Literal["audit_ready", "incomplete"]


class RecordBlockOut(ApiModel):
    id: uuid.UUID
    name: str


class RecordProductOut(ApiModel):
    name: str
    rate: Decimal
    rate_unit: str
    rate_basis: str
    total_qty: Decimal
    total_unit: str


class SprayRecordOut(ApiModel):
    operation_id: uuid.UUID
    date: date
    start_at: datetime | None
    end_at: datetime | None
    blocks: list[RecordBlockOut]
    type: str
    target: str | None
    products: list[RecordProductOut]
    applicators: list[str]
    equipment: list[str]
    area_ha: Decimal
    harvest_from: date | None
    reentry_until: datetime | None
    missing: list[str]
    warnings: list[str]
    status: RecordStatus


class SpraySummaryOut(ApiModel):
    records: int
    missing_fields: int
    blocks_in_phi: int
    blocks_reentry_closed: int
    source: Literal["calculated"] = "calculated"


class SprayRecordsOut(ApiModel):
    summary: SpraySummaryOut
    records: list[SprayRecordOut]


class FertiliserRecordOut(ApiModel):
    operation_id: uuid.UUID
    date: date
    blocks: list[RecordBlockOut]
    type: str
    products: list[RecordProductOut]
    area_ha: Decimal
    n_kg_ha: Decimal | None
    p2o5_kg_ha: Decimal | None
    k2o_kg_ha: Decimal | None
    missing: list[str]
    status: RecordStatus


class FertiliserSummaryOut(ApiModel):
    n_kg_ha: Decimal | None
    p2o5_kg_ha: Decimal | None
    k2o_kg_ha: Decimal | None
    area_ha: Decimal | None
    missing_fields: int
    source: Literal["calculated"] = "calculated"


class FertiliserRecordsOut(ApiModel):
    summary: FertiliserSummaryOut
    records: list[FertiliserRecordOut]


class IrrigationRecordOut(ApiModel):
    event_id: uuid.UUID
    start_at: datetime
    date: date
    blocks: list[RecordBlockOut]
    valves: int
    duration_min: int
    depth_mm: Decimal
    volume_m3: Decimal
    source: str


class IrrigationSummaryOut(ApiModel):
    events: int
    volume_m3: Decimal
    source: Literal["calculated"] = "calculated"


class IrrigationRecordsOut(ApiModel):
    summary: IrrigationSummaryOut
    records: list[IrrigationRecordOut]
