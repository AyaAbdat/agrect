import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.modules.farms.models import WeatherSource


def _to_decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or not isinstance(value, int | str | float):
        raise ValueError("invalid decimal")
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid decimal") from exc


Coordinate = Annotated[
    Decimal,
    BeforeValidator(_to_decimal),
    Field(max_digits=12, decimal_places=6, allow_inf_nan=False),
]


class WeatherSourceUpdate(BaseModel):
    weather_source: WeatherSource
    lat: Coordinate
    lon: Coordinate
    timezone: str | None = None


class FarmOut(BaseModel):
    id: uuid.UUID
    name: str
    lat: Coordinate | None
    lon: Coordinate | None
    timezone: str
    weather_source: WeatherSource
    version: int
    has_logo: bool = False


# --- farm border (D-126) ---
BorderSource = Literal["walk", "map", "typed"]


class BorderPoint(BaseModel):
    lat: Coordinate
    lon: Coordinate
    source: BorderSource
    accuracy_m: Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=1)] | None = None


class BorderIn(BaseModel):
    points: list[BorderPoint]
    reason: str | None = Field(default=None, max_length=500)


class BorderMeasure(BaseModel):
    area_ha: Decimal
    perimeter_m: Decimal
    source: Literal["calculated"] = "calculated"


class BorderOut(BaseModel):
    points: list[BorderPoint]
    area_ha: Decimal | None
    perimeter_m: Decimal | None
    source: Literal["calculated"] = "calculated"
    updated_at: datetime | None
    updated_by_name: str | None
    version: int
