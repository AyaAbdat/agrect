"""Stored hourly series for one weather parameter, split into recorded and forecast (D-113).

Reads what is stored (the jobs keep it fresh); it never calls the weather service itself.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.farms.models import Farm
from app.modules.weather.models import WeatherHourly

Parameter = Literal[
    "temp_c",
    "rh_pct",
    "rain_mm",
    "wind_ms",
    "gust_ms",
    "rad_wm2",
    "et0_mm",
    "dewpoint_c",
    "vpd_kpa",
]
UNITS: dict[str, str] = {
    "temp_c": "degc",
    "rh_pct": "pct",
    "rain_mm": "mm",
    "wind_ms": "m_s",
    "gust_ms": "m_s",
    "rad_wm2": "w_m2",
    "et0_mm": "mm",
    "dewpoint_c": "degc",
    "vpd_kpa": "kpa",
}
MAX_DAYS = 400


class HourPoint(BaseModel):
    ts: datetime
    value: Decimal
    is_forecast: bool
    source: str


class SeriesStats(BaseModel):
    count: int
    min: Decimal | None
    max: Decimal | None
    mean: Decimal | None


class HourlySeriesOut(BaseModel):
    parameter: str
    unit: str
    date_from: date
    date_to: date
    points: list[HourPoint]
    recorded: SeriesStats
    forecast: SeriesStats


def series_stats(values: list[Decimal]) -> SeriesStats:
    """Count, minimum, maximum and arithmetic mean of the stored hourly values."""
    if not values:
        return SeriesStats(count=0, min=None, max=None, mean=None)
    return SeriesStats(
        count=len(values),
        min=min(values),
        max=max(values),
        mean=sum(values, Decimal(0)) / len(values),
    )


def read_hourly_series(
    db: Session, farm: Farm, parameter: str, date_from: date | None, date_to: date | None
) -> HourlySeriesOut:
    if parameter not in UNITS:
        raise AppError("validation_error", 422, {"parameter": "weather.parameter_unknown"})
    zone = ZoneInfo(farm.timezone)
    today = datetime.now(UTC).astimezone(zone).date()
    start = date_from or today
    end = date_to or start
    if end < start:
        raise AppError("validation_error", 422, {"to": "weather.range_invalid"})
    if (end - start).days > MAX_DAYS:
        raise AppError("validation_error", 422, {"to": "weather.range_too_long"})
    column = getattr(WeatherHourly, parameter)
    rows = db.execute(
        select(WeatherHourly.ts, column, WeatherHourly.is_forecast, WeatherHourly.source)
        .where(
            WeatherHourly.farm_id == farm.id,
            WeatherHourly.ts >= datetime.combine(start, datetime.min.time(), zone),
            WeatherHourly.ts < datetime.combine(end + timedelta(days=1), datetime.min.time(), zone),
            column.is_not(None),
        )
        .order_by(WeatherHourly.ts)
    ).all()
    points = [
        HourPoint(
            ts=ts,
            value=value,
            is_forecast=is_forecast,
            source=source.value if hasattr(source, "value") else str(source),
        )
        for ts, value, is_forecast, source in rows
    ]
    return HourlySeriesOut(
        parameter=parameter,
        unit=UNITS[parameter],
        date_from=start,
        date_to=end,
        points=points,
        recorded=series_stats([p.value for p in points if not p.is_forecast]),
        forecast=series_stats([p.value for p in points if p.is_forecast]),
    )
