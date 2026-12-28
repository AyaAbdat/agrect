from __future__ import annotations

import re
import uuid
from datetime import date as Date
from datetime import datetime, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.modules.labour.models import WorkerKind, WorkerRole
from app.modules.operations.models import OperationType
from app.modules.operations.schemas import ApiModel, OptionalDecimal


class WorkerIn(BaseModel):
    name: str
    role: WorkerRole
    kind: WorkerKind
    phone: str | None = None
    active: bool = True


class WorkerPatch(BaseModel):
    name: str | None = None
    role: WorkerRole | None = None
    kind: WorkerKind | None = None
    phone: str | None = None
    active: bool | None = None
    reason: str | None = None


class WorkerAccessOut(ApiModel):
    parts: list[str] = Field(default_factory=list)
    all_blocks: bool = True
    block_ids: list[uuid.UUID] = Field(default_factory=list)
    can_add: bool = False
    actions: list[str] = Field(default_factory=list)
    money: list[str] = Field(default_factory=list)


class WorkerOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    name: str
    role: WorkerRole
    kind: WorkerKind
    phone: str | None
    active: bool
    version: int
    created_at: datetime
    updated_at: datetime
    # Login and access (D-123). status: no_app, invited, active, removed.
    status: str = "no_app"
    email: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    has_photo: bool = False
    invite_expires_at: datetime | None = None
    access: WorkerAccessOut = Field(default_factory=WorkerAccessOut)


class WorkerListOut(ApiModel):
    workers: list[WorkerOut]


AttendanceStatus = Literal["present", "absent", "half_day", "leave"]


def _parse_clock(value: object) -> object:
    """Local "HH:MM"; an empty text clears the field."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError("invalid time")
    if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) is None:
        raise ValueError("invalid time")
    return time.fromisoformat(value)


Clock = Annotated[time | None, BeforeValidator(_parse_clock)]


class WorkdayIn(BaseModel):
    workday_start: Clock = None
    workday_end: Clock = None
    late_after: Clock = None


class WorkdayTimes(ApiModel):
    """Local times as HH:MM; null = the farm has not set it."""

    workday_start: str | None
    workday_end: str | None
    late_after: str | None


class WorkdayOut(WorkdayTimes):
    version: int


class AttendanceItemIn(BaseModel):
    worker_id: uuid.UUID
    status: AttendanceStatus | None = None
    # Older clients: used when status is left out.
    present: bool | None = None
    arrival_time: Clock = None
    departure_time: Clock = None
    # Left out: a total typed earlier stays.
    hours: OptionalDecimal = None
    note: str | None = Field(default=None, max_length=500)


class AttendancePut(BaseModel):
    date: Date
    items: list[AttendanceItemIn] = Field(default_factory=list, max_length=2000)


class AttendanceItemOut(ApiModel):
    worker_id: uuid.UUID
    worker_name: str
    date: Date
    status: AttendanceStatus
    present: bool
    arrival_time: str | None
    departure_time: str | None
    hours: Decimal | None
    # Where the hours come from: the two times, or a typed total.
    source: Literal["entered", "calculated"]
    # Only on a full day; null when the time or the setting is missing.
    late: bool | None
    left_early: bool | None
    note: str | None


class AttendancePersonOut(ApiModel):
    worker_id: uuid.UUID
    worker_name: str
    role: WorkerRole
    has_app: bool


class AttendanceDayOut(ApiModel):
    date: Date
    items: list[AttendanceItemOut]
    people: list[AttendancePersonOut]
    workday: WorkdayTimes
    filled_by_name: str | None
    filled_at: datetime | None
    edited_by_name: str | None
    edited_at: datetime | None
    # Null until the day's sheet is saved; send it back as If-Match to change the sheet.
    version: int | None


class AttendanceTodayOut(ApiModel):
    date: Date
    due: bool


class AttendanceSummaryRowOut(ApiModel):
    worker_id: uuid.UUID
    worker_name: str
    days_present: int
    half_days: int
    leave_days: int
    absent_days: int
    late_days: int
    early_days: int
    hours: Decimal
    # Days at work whose hours are unknown: the total leaves them out.
    days_without_hours: int
    # Null when labour is not counted (D-129) or no day has both hours and a wage.
    labour_dzd: Decimal | None
    days_without_wage: int
    source: Literal["calculated"] = "calculated"


class AttendanceSummaryOut(ApiModel):
    date_from: Date
    date_to: Date
    labour_counted: bool
    workers: list[AttendanceSummaryRowOut]


class PersonAttendanceOut(ApiModel):
    month: str
    labour_counted: bool
    totals: AttendanceSummaryRowOut
    days: list[AttendanceItemOut]


class NormCropOut(ApiModel):
    id: uuid.UUID
    code: str
    name: dict[str, str]


class LabourNormOut(ApiModel):
    operation_type: OperationType
    crop: NormCropOut | None
    total_hours: Decimal
    total_area_ha: Decimal
    h_per_ha: Decimal | None
    operations_count: int
    source: Literal["calculated"] = "calculated"


class LabourNormListOut(ApiModel):
    season: int
    rows: list[LabourNormOut]
