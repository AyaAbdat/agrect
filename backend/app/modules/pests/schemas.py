import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.operations.schemas import ApiModel

TrapKind = Literal["pheromone", "sticky", "light", "camera", "other"]
TrapStatus = Literal["no_threshold", "no_count", "below", "above"]


class TrapIn(BaseModel):
    name: str = Field(max_length=120)
    pest: str = Field(max_length=120)
    kind: TrapKind = "pheromone"
    threshold: Decimal | None = None
    lat: Decimal | None = None
    lon: Decimal | None = None
    lure_replaced_on: date | None = None
    notes: str | None = None


class TrapPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    pest: str | None = Field(default=None, max_length=120)
    kind: TrapKind | None = None
    threshold: Decimal | None = None
    lat: Decimal | None = None
    lon: Decimal | None = None
    lure_replaced_on: date | None = None
    notes: str | None = None
    active: bool | None = None


class CountIn(BaseModel):
    observed_on: date | None = None
    count: int
    notes: str | None = None
    done_by_worker_id: uuid.UUID | None = None


class TrapOut(ApiModel):
    id: uuid.UUID
    block_id: uuid.UUID
    name: str
    pest: str
    kind: str
    threshold: Decimal | None
    lat: Decimal | None
    lon: Decimal | None
    lure_replaced_on: date | None
    notes: str | None
    active: bool
    version: int
    latest_count: int | None
    latest_on: date | None
    count_today: int | None
    trend_pct: Decimal | None
    days_above: int | None
    status: TrapStatus


class PressureOut(ApiModel):
    pest: str
    traps: int
    traps_above: int
    traps_counted: int
    latest_total: int


class TrapListOut(ApiModel):
    today: date
    traps: list[TrapOut]
    pressure: list[PressureOut]


class DayOut(ApiModel):
    day: date
    count: int | None


class CountOut(ApiModel):
    id: uuid.UUID
    observed_on: date
    count: int
    notes: str | None


class TrapDetailOut(ApiModel):
    today: date
    trap: TrapOut
    days: list[DayOut]
    counts: list[CountOut]
