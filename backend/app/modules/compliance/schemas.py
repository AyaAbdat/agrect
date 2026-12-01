import uuid
from datetime import date
from typing import Literal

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
