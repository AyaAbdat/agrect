"""Dashboards: daily series of stored values, and saved charts built from them.

Series read stored rows only (no fetch, no new formula). A day without a stored
value is absent from the points, never 0 (D-096). Saved charts hold 1–2 series
and a date range; they are versioned with If-Match like every other record (D-097).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.dashboards.models import DashboardChart
from app.modules.dashboards.schemas import (
    ChartIn,
    ChartListOut,
    ChartOut,
    ChartPatch,
    ChartRange,
    ChartRangeOut,
    ChartSeriesItem,
    ChartSeriesOut,
    MetricGroup,
    MetricScope,
    PointSource,
    RangePreset,
    SeriesMetricOut,
    SeriesOut,
    SeriesPointOut,
)
from app.modules.farms.models import Farm
from app.modules.harvest.models import HarvestEntry
from app.modules.registry.models import Block
from app.modules.soilwater.calc import water_left
from app.modules.soilwater.models import IrrigationEvent, IrrigationSource, WaterBalanceDaily
from app.modules.weather.models import WeatherDaily
from app.modules.weather.service import (
    chill_portions_status,
    effective_gdd_setting,
    gdd_for_row,
)

MAX_RANGE_DAYS = 731
DEFAULT_RANGE_DAYS = 30
MAX_SERIES = 2
TITLE_MAX = 200


@dataclass(frozen=True)
class SeriesMetric:
    code: str
    group: MetricGroup
    unit: str | None
    scope: MetricScope
    available: bool = True


_W, _S, _I, _H, _P = (
    MetricGroup.weather,
    MetricGroup.soil_water,
    MetricGroup.irrigation,
    MetricGroup.harvest,
    MetricGroup.pests,
)
_FARM, _BLOCK = MetricScope.farm, MetricScope.block

METRICS: tuple[SeriesMetric, ...] = (
    SeriesMetric("tmin", _W, "degc", _FARM),
    SeriesMetric("tmax", _W, "degc", _FARM),
    SeriesMetric("tmean", _W, "degc", _FARM),
    SeriesMetric("rain", _W, "mm", _FARM),
    SeriesMetric("et0", _W, "mm", _FARM),
    SeriesMetric("vpd", _W, "kpa", _FARM),
    SeriesMetric("frost_hours", _W, "h", _FARM),
    SeriesMetric("heat_hours", _W, "h", _FARM),
    SeriesMetric("gdd_day", _W, "degc_day", _BLOCK),
    SeriesMetric("gdd_cumulative", _W, "degc_day", _BLOCK),
    SeriesMetric("chill", _W, "portions", _FARM),
    SeriesMetric("water_left_mm", _S, "mm", _BLOCK),
    SeriesMetric("depletion_mm", _S, "mm", _BLOCK),
    SeriesMetric("crop_water_use_mm", _S, "mm", _BLOCK),
    SeriesMetric("applied_mm", _I, "mm", _BLOCK),
    SeriesMetric("kg", _H, "kg", _BLOCK),
    SeriesMetric("pest_count", _P, "count", _BLOCK, available=False),
)
_BY_CODE = {metric.code: metric for metric in METRICS}

Point = tuple[date, Decimal, PointSource]


def list_metrics() -> list[SeriesMetricOut]:
    return [
        SeriesMetricOut(
            code=metric.code,
            group=metric.group,
            unit=metric.unit,
            scope=metric.scope,
            available=metric.available,
        )
        for metric in METRICS
    ]


# --- series --------------------------------------------------------------------


def _farm_today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _check_span(start: date, end: date, field: str) -> None:
    if end < start:
        raise AppError("validation_error", 422, {field: "series.range_invalid"})
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise AppError("validation_error", 422, {field: "series.range_too_long"})


def _series_range(farm: Farm, date_from: date | None, date_to: date | None) -> tuple[date, date]:
    end = date_to if date_to is not None else _farm_today(farm)
    start = date_from if date_from is not None else end - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    _check_span(start, end, "to")
    return start, end


def _weather_rows(db: Session, farm_id: uuid.UUID, start: date, end: date) -> list[WeatherDaily]:
    return list(
        db.scalars(
            select(WeatherDaily)
            .where(
                WeatherDaily.farm_id == farm_id,
                WeatherDaily.date >= start,
                WeatherDaily.date <= end,
            )
            .order_by(WeatherDaily.date)
        ).all()
    )


def _weather_points(field: str, source: PointSource | None) -> Callable[..., list[Point]]:
    """A stored weather_daily column; source = the row's label unless a fixed one is given."""

    def points(db: Session, farm: Farm, _block: Block | None, start: date, end: date):
        found: list[Point] = []
        for row in _weather_rows(db, farm.id, start, end):
            value = getattr(row, field)
            if value is not None:
                found.append((row.date, Decimal(value), source or row.source))
        return found

    return points


def _gdd_day(db: Session, farm: Farm, block: Block, start: date, end: date) -> list[Point]:
    """Daily degree days with the block's effective setting (D-061); none without a setting."""
    setting = effective_gdd_setting(db, block)
    if setting is None:
        return []
    found: list[Point] = []
    for row in _weather_rows(db, farm.id, start, end):
        gdd = gdd_for_row(row, setting)
        if gdd is not None:
            found.append((row.date, gdd, "calculated"))
    return found


def _gdd_cumulative(db: Session, farm: Farm, block: Block, start: date, end: date) -> list[Point]:
    """Degree days summed from the setting's start date (as block_degree_days_at, D-085)."""
    setting = effective_gdd_setting(db, block)
    if setting is None or setting.start_date is None or end < setting.start_date:
        return []
    total = Decimal(0)
    found: list[Point] = []
    for row in _weather_rows(db, farm.id, setting.start_date, end):
        gdd = gdd_for_row(row, setting)
        if gdd is None:
            continue
        total += gdd
        if row.date >= start:
            found.append((row.date, total, "calculated"))
    return found


def _chill(db: Session, farm: Farm, _block: Block | None, start: date, end: date) -> list[Point]:
    """Stored daily chill portions, labelled with their own status (D-065)."""
    status = chill_portions_status()
    return [
        (row.date, row.chill_portions, status)
        for row in _weather_rows(db, farm.id, start, end)
        if row.chill_portions is not None
    ]


def _balance_points(
    pick: Callable[[WaterBalanceDaily], Decimal | None],
) -> Callable[..., list[Point]]:
    def points(db: Session, _farm: Farm, block: Block, start: date, end: date):
        rows = db.scalars(
            select(WaterBalanceDaily)
            .where(
                WaterBalanceDaily.block_id == block.id,
                WaterBalanceDaily.date >= start,
                WaterBalanceDaily.date <= end,
            )
            .order_by(WaterBalanceDaily.date)
        ).all()
        found: list[Point] = []
        for row in rows:
            value = pick(row)
            if value is not None:
                found.append((row.date, value, "calculated"))
        return found

    return points


def _water_left(row: WaterBalanceDaily) -> Decimal | None:
    """Water left in the root zone (soilwater.calc.water_left), as compare (D-085)."""
    taw, depletion = row.taw_mm, row.depletion_mm
    if taw is None or taw <= 0 or depletion is None or depletion < 0:
        return None
    return water_left(taw, depletion)[0]


def _applied(db: Session, farm: Farm, block: Block, start: date, end: date) -> list[Point]:
    """Gross depth of the events starting on each farm-local day; measured if all were."""
    zone = ZoneInfo(farm.timezone)
    first = datetime.combine(start, time(0), tzinfo=zone)
    last = datetime.combine(end + timedelta(days=1), time(0), tzinfo=zone)
    events = db.scalars(
        select(IrrigationEvent).where(
            IrrigationEvent.farm_id == farm.id,
            IrrigationEvent.block_id == block.id,
            IrrigationEvent.start_at >= first,
            IrrigationEvent.start_at < last,
        )
    ).all()
    by_day: dict[date, list[IrrigationEvent]] = defaultdict(list)
    for event in events:
        started = event.start_at if event.start_at.tzinfo else event.start_at.replace(tzinfo=UTC)
        by_day[started.astimezone(zone).date()].append(event)
    found: list[Point] = []
    for day in sorted(by_day):
        day_events = by_day[day]
        measured = all(event.source == IrrigationSource.measured for event in day_events)
        found.append(
            (
                day,
                sum((event.depth_mm for event in day_events), Decimal(0)),
                "measured" if measured else "calculated",
            )
        )
    return found


def _harvest_kg(db: Session, _farm: Farm, block: Block, start: date, end: date) -> list[Point]:
    """kg harvested on each day (all passes)."""
    rows = db.execute(
        select(HarvestEntry.date, func.sum(HarvestEntry.kg))
        .where(
            HarvestEntry.block_id == block.id,
            HarvestEntry.date >= start,
            HarvestEntry.date <= end,
        )
        .group_by(HarvestEntry.date)
        .order_by(HarvestEntry.date)
    ).all()
    return [(day, Decimal(kg), "calculated") for day, kg in rows]


_POINTS: dict[str, Callable[..., list[Point]]] = {
    "tmin": _weather_points("tmin_c", None),
    "tmax": _weather_points("tmax_c", None),
    "tmean": _weather_points("tmean_c", None),
    "rain": _weather_points("rain_mm", None),
    "et0": _weather_points("et0_mm", None),
    "vpd": _weather_points("vpd_max_kpa", None),
    "frost_hours": _weather_points("frost_h", "calculated"),
    "heat_hours": _weather_points("heat_h", "calculated"),
    "gdd_day": _gdd_day,
    "gdd_cumulative": _gdd_cumulative,
    "chill": _chill,
    "water_left_mm": _balance_points(_water_left),
    "depletion_mm": _balance_points(lambda row: row.depletion_mm),
    "crop_water_use_mm": _balance_points(lambda row: row.etc_mm),
    "applied_mm": _applied,
    "kg": _harvest_kg,
}


def _farm_block(db: Session, farm: Farm, block_id: uuid.UUID) -> Block:
    block = db.get(Block, block_id)
    if block is None or block.farm_id != farm.id:
        raise AppError("block.not_found", 404)
    return block


def series(
    db: Session,
    farm: Farm,
    metric: str,
    block_id: uuid.UUID | None,
    date_from: date | None,
    date_to: date | None,
) -> SeriesOut:
    found = _BY_CODE.get(metric)
    if found is None:
        raise AppError("validation_error", 422, {"metric": "series.metric_unknown"})
    if not found.available:
        raise AppError("validation_error", 422, {"metric": "series.metric_unavailable"})
    start, end = _series_range(farm, date_from, date_to)
    block: Block | None = None
    if found.scope == MetricScope.block:
        if block_id is None:
            raise AppError("validation_error", 422, {"block_id": "series.block_required"})
        block = _farm_block(db, farm, block_id)
    points = _POINTS[found.code](db, farm, block, start, end)
    return SeriesOut(
        metric=found.code,
        unit=found.unit,
        block_id=None if block is None else block.id,
        date_from=start,
        date_to=end,
        points=[SeriesPointOut(date=day, value=value, source=src) for day, value, src in points],
    )


# --- saved charts ------------------------------------------------------------------


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _title(value: str) -> str:
    title = value.strip()
    if not title:
        raise AppError("validation_error", 422, {"title": "dashboard.title_required"})
    if len(title) > TITLE_MAX:
        raise AppError("validation_error", 422, {"title": "dashboard.title_too_long"})
    return title


def _series_json(db: Session, farm: Farm, items: list[ChartSeriesItem]) -> list[dict[str, Any]]:
    """1–2 known, available metrics; block metrics need one of the farm's blocks."""
    if not 1 <= len(items) <= MAX_SERIES:
        raise AppError("validation_error", 422, {"series": "dashboard.series_count"})
    stored: list[dict[str, Any]] = []
    for item in items:
        metric = _BY_CODE.get(item.metric)
        if metric is None:
            raise AppError("validation_error", 422, {"series": "dashboard.metric_unknown"})
        if not metric.available:
            raise AppError("validation_error", 422, {"series": "series.metric_unavailable"})
        block_id: uuid.UUID | None = None
        if metric.scope == MetricScope.block:
            if item.block_id is None:
                raise AppError("validation_error", 422, {"series": "dashboard.block_required"})
            block_id = _farm_block(db, farm, item.block_id).id
        stored.append(
            {"metric": metric.code, "block_id": None if block_id is None else str(block_id)}
        )
    return stored


def _range_json(value: ChartRange) -> dict[str, Any]:
    """Custom ranges carry both dates (same limits as a series); presets carry none."""
    if value.preset != RangePreset.custom:
        return {"preset": value.preset.value, "from": None, "to": None}
    if value.date_from is None or value.date_to is None:
        raise AppError("validation_error", 422, {"range": "dashboard.range_dates_required"})
    _check_span(value.date_from, value.date_to, "range")
    return {
        "preset": value.preset.value,
        "from": value.date_from.isoformat(),
        "to": value.date_to.isoformat(),
    }


def _chart_out(row: DashboardChart) -> ChartOut:
    raw_range = row.range
    raw_from, raw_to = raw_range.get("from"), raw_range.get("to")
    return ChartOut(
        id=row.id,
        farm_id=row.farm_id,
        title=row.title,
        series=[
            ChartSeriesOut(
                metric=item["metric"],
                block_id=None if item.get("block_id") is None else uuid.UUID(item["block_id"]),
            )
            for item in row.series
        ],
        range=ChartRangeOut(
            preset=RangePreset(raw_range["preset"]),
            date_from=None if raw_from is None else date.fromisoformat(raw_from),
            date_to=None if raw_to is None else date.fromisoformat(raw_to),
        ),
        position=row.position,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _chart_or_404(db: Session, farm: Farm, chart_id: uuid.UUID) -> DashboardChart:
    row = db.get(DashboardChart, chart_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("dashboard.chart_not_found", 404)
    return row


def list_charts(db: Session, farm: Farm) -> ChartListOut:
    rows = db.scalars(
        select(DashboardChart)
        .where(DashboardChart.farm_id == farm.id)
        .order_by(DashboardChart.position, DashboardChart.created_at, DashboardChart.id)
    ).all()
    return ChartListOut(charts=[_chart_out(row) for row in rows])


def create_chart(db: Session, farm: Farm, body: ChartIn) -> ChartOut:
    title = _title(body.title)
    stored_series = _series_json(db, farm, body.series)
    stored_range = _range_json(body.range)
    position = body.position
    if position is None:
        last = db.scalar(
            select(func.max(DashboardChart.position)).where(DashboardChart.farm_id == farm.id)
        )
        position = 0 if last is None else last + 1
    row = DashboardChart(
        farm_id=farm.id,
        title=title,
        series=stored_series,
        range=stored_range,
        position=position,
        version=1,
        updated_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _chart_out(row)


def update_chart(
    db: Session, farm: Farm, chart_id: uuid.UUID, body: ChartPatch, if_match: str | None
) -> ChartOut:
    row = _chart_or_404(db, farm, chart_id)
    _require_if_match(row.version, if_match)
    if body.title is not None:
        row.title = _title(body.title)
    if body.series is not None:
        row.series = _series_json(db, farm, body.series)
    if body.range is not None:
        row.range = _range_json(body.range)
    if body.position is not None:
        row.position = body.position
    row.version += 1
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _chart_out(row)


def delete_chart(db: Session, farm: Farm, chart_id: uuid.UUID, if_match: str | None) -> None:
    row = _chart_or_404(db, farm, chart_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()
