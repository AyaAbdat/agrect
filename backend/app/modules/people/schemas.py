import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.labour.schemas import WorkerOut
from app.modules.operations.schemas import ApiModel

QualificationKind = Literal["spray_applicator", "first_aid", "hygiene", "health_safety", "other"]


class QualificationIn(BaseModel):
    kind: QualificationKind
    title: str | None = Field(default=None, max_length=200)
    obtained_on: date
    expires_on: date | None = None


class QualificationPatch(BaseModel):
    kind: QualificationKind | None = None
    title: str | None = Field(default=None, max_length=200)
    obtained_on: date | None = None
    expires_on: date | None = None


class QualificationOut(ApiModel):
    id: uuid.UUID
    worker_id: uuid.UUID
    kind: str
    title: str | None
    obtained_on: date
    expires_on: date | None
    valid_today: bool
    expiring_60d: bool
    has_file: bool = False
    mime: str | None = None
    version: int


class PersonRowOut(ApiModel):
    worker: WorkerOut
    login: bool
    qualifications: int
    expiring_60d: int
    spray_trained: bool


class PeopleSummaryOut(ApiModel):
    people: int
    with_login: int
    trained_spray_applicators: int
    expiring_60d: int
    source: Literal["calculated"] = "calculated"


class PeopleOut(ApiModel):
    summary: PeopleSummaryOut
    people: list[PersonRowOut]


class PersonRecordOut(ApiModel):
    operation_id: uuid.UUID
    date: date
    type: str
    block_id: uuid.UUID
    block_name: str
    role: Literal["applicator"] = "applicator"


class PersonOut(ApiModel):
    worker: WorkerOut
    login: bool
    qualifications: list[QualificationOut]
    records: list[PersonRecordOut]
