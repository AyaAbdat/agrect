from __future__ import annotations

import enum
import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.operations.schemas import ApiModel

# Chill portions keep their own label (D-065): calculated_unverified until the reference passes.
PointSource = Literal["measured", "estimated", "calculated", "entered", "calculated_unverified"]


class MetricGroup(enum.StrEnum):
    weather = "weather"
    soil_water = "soil_water"
    irrigation = "irrigation"
    harvest = "harvest"
    pests = "pests"


class MetricScope(enum.StrEnum):
    farm = "farm"
    block = "block"


class RangePreset(enum.StrEnum):
    last_7d = "last_7d"
    last_30d = "last_30d"
    season = "season"
    custom = "custom"


class SeriesMetricOut(ApiModel):
    code: str
    group: MetricGroup
    unit: str | None
    scope: MetricScope
    available: bool


class SeriesPointOut(ApiModel):
    date: Date
    value: Decimal
    source: PointSource


class SeriesOut(ApiModel):
    metric: str
    unit: str | None
    block_id: uuid.UUID | None
    date_from: Date
    date_to: Date
    points: list[SeriesPointOut]


class ChartSeriesItem(BaseModel):
    metric: str
    block_id: uuid.UUID | None = None


class ChartRange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    preset: RangePreset
    date_from: Date | None = Field(default=None, alias="from")
    date_to: Date | None = Field(default=None, alias="to")


class ChartIn(BaseModel):
    title: str
    series: list[ChartSeriesItem]
    range: ChartRange
    position: int | None = Field(default=None, ge=0)


class ChartPatch(BaseModel):
    title: str | None = None
    series: list[ChartSeriesItem] | None = None
    range: ChartRange | None = None
    position: int | None = Field(default=None, ge=0)


class ChartSeriesOut(ApiModel):
    metric: str
    block_id: uuid.UUID | None


class ChartRangeOut(ApiModel):
    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    preset: RangePreset
    date_from: Date | None = Field(alias="from")
    date_to: Date | None = Field(alias="to")


class ChartOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    title: str
    series: list[ChartSeriesOut]
    range: ChartRangeOut
    position: int
    version: int
    created_at: datetime
    updated_at: datetime


class ChartListOut(ApiModel):
    charts: list[ChartOut]
