import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.operations.schemas import ApiModel

RecordType = Literal["document", "lab_analysis", "equipment_check"]


class RecordPatch(BaseModel):
    kind: str | None = None
    title: str | None = Field(default=None, max_length=200)
    block_id: uuid.UUID | None = None
    record_date: date | None = None
    due_on: date | None = None
    result: Literal["pass", "fail"] | None = None
    provider: str | None = Field(default=None, max_length=200)
    version_label: str | None = Field(default=None, max_length=40)
    notes: str | None = None


class RecordOut(ApiModel):
    id: uuid.UUID
    record_type: str
    kind: str
    title: str
    block_id: uuid.UUID | None
    block_name: str | None
    record_date: date | None
    due_on: date | None
    due_soon: bool
    overdue: bool
    result: str | None
    provider: str | None
    version_label: str | None
    notes: str | None
    has_file: bool
    mime: str | None
    version: int


class RecordSummaryOut(ApiModel):
    count: int
    due_30d: int
    overdue: int
    failed: int
    source: Literal["calculated"] = "calculated"


class RecordListOut(ApiModel):
    summary: RecordSummaryOut
    records: list[RecordOut]


class PermitPatch(BaseModel):
    permit_needed: Literal["yes", "no", "unsure"] | None = None
    permit_expires_on: date | None = None
    allowed_m3: Decimal | None = None
    allowed_per: Literal["year", "season", "month"] | None = None
    conditions: str | None = None


class WaterSourceRowOut(ApiModel):
    id: uuid.UUID
    name: str
    kind: str
    ec_ds_m: Decimal | None
    permit_needed: str | None
    permit_expires_on: date | None
    expires_in_days: int | None
    allowed_m3: Decimal | None
    allowed_per: str | None
    conditions: str | None
    has_file: bool
    mime: str | None
    period_from: date | None
    period_to: date | None
    used_m3: Decimal | None
    left_m3: Decimal | None
    blocks: list[str]
    pumps: int
    version: int


class WaterSourcesOut(ApiModel):
    today: date
    sources: list[WaterSourceRowOut]
    water_analyses: int


class FeatureIn(BaseModel):
    kind: str
    name: str | None = Field(default=None, max_length=160)
    geometry: dict[str, Any]
    notes: str | None = None


class FeaturePatch(BaseModel):
    kind: str | None = None
    name: str | None = Field(default=None, max_length=160)
    notes: str | None = None


class FeatureOut(ApiModel):
    id: uuid.UUID
    kind: str
    name: str | None
    geometry: dict[str, Any]
    area_ha: Decimal | None
    notes: str | None
    has_file: bool
    mime: str | None
    version: int


class FeatureListOut(ApiModel):
    counts: dict[str, int]
    features: list[FeatureOut]


class AuditQualificationOut(ApiModel):
    id: uuid.UUID
    worker_name: str
    kind: str
    title: str | None
    obtained_on: date
    expires_on: date | None
    valid: bool
    has_file: bool


class AuditReadinessOut(ApiModel):
    records_incomplete: int
    records_total: int
    documents_expired: int
    qualifications_expired: int
    permits_expired: int
    equipment_failed: int
    analyses: int
    files: int
    source: Literal["calculated"] = "calculated"


class AuditPackOut(ApiModel):
    farm_name: str
    season: int
    date_from: date
    date_to: date
    generated_on: date
    readiness: AuditReadinessOut
    qualifications: list[AuditQualificationOut]
