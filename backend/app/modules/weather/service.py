"""Store Open-Meteo hours and derive farm-local daily weather.

Reads refresh the farm when the newest ``issued_at`` is older than 60 minutes
(D-045). A failed fetch keeps the stored rows and marks the response stale.
"""

import hashlib
import json
import logging
import threading
import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.events import publish
from app.modules.catalog.models import Crop
from app.modules.catalog.schemas import LocalizedName
from app.modules.farms.models import Farm
from app.modules.farms.service import read_lat_lon
from app.modules.registry.models import Block
from app.modules.weather.calc import (
    CalendarDayAverage,
    CalendarDayTemps,
    average_by_calendar_day,
    chill_hours,
    chill_portions,
    count_hours_at_or_above,
    count_hours_at_or_below,
    dewpoint_c,
    gdd_average,
    gdd_single_sine,
    radiation_sum_jcm2,
    vpd_kpa,
)
from app.modules.weather.client import (
    ArchiveDay,
    HourlyObservation,
    WeatherProviderError,
    fetch_archive,
    fetch_forecast,
    year_chunks,
)
from app.modules.weather.models import (
    EffectiveGddSetting,
    FarmThresholds,
    GddMethod,
    GddSetting,
    GddSettingBlock,
    HistoryDaily,
    WeatherDaily,
    WeatherHourly,
)
from app.modules.weather.schemas import (
    BlockGddSettingOut,
    ChillOut,
    DailyOut,
    DailyRowOut,
    DegreeDayPoint,
    DegreeDaysOut,
    ForecastDayOut,
    ForecastHourOut,
    ForecastOut,
    GddSettingBrief,
    GddSettingIn,
    GddSettingListItem,
    GddSettingOut,
    HistoryStatusOut,
    NowOut,
    RefreshOut,
    ThresholdsIn,
    ThresholdsOut,
)

logger = logging.getLogger(__name__)

SOURCE = "estimated"
STALE_AFTER = timedelta(minutes=60)
ARCHIVE_LAG_DAYS = 6
COMPLETE_YEAR_DAYS = 360
HISTORY_ENSURE_TIMEOUT_S = 5.0
_UPSERT_CHUNK = 400
_state_guard = threading.Lock()
_farm_locks: dict[uuid.UUID, threading.Lock] = {}
_holders: dict[uuid.UUID, int] = {}
_jobs: dict[uuid.UUID, threading.Thread] = {}

_FROST_MIN = Decimal("-10")
_FROST_MAX = Decimal("10")
_HEAT_MIN = Decimal("25")
_HEAT_MAX = Decimal("50")
_VPD_MIN = Decimal("0")
_VPD_MAX = Decimal("10")
_BASE_MIN = Decimal("-5")
_BASE_MAX = Decimal("20")
_UPPER_MAX = Decimal("45")

# D-065: status flips to "calculated" once the agronomist reference file is present
# and test_reference_values passes.
_CHILL_PORTIONS_REFERENCE = (
    Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "chill_portions_reference.json"
)


def refresh(db: Session, farm: Farm) -> RefreshOut:
    """Fetch Open-Meteo and upsert hourly and daily rows for this farm."""
    latitude, longitude = read_lat_lon(db, farm)
    if latitude is None or longitude is None:
        raise AppError("weather.location_required", 422)
    observations = fetch_forecast(latitude, longitude)
    if not observations:
        raise WeatherProviderError("open-meteo returned no hours")
    issued_at = datetime.now(UTC)
    zone = _zone(farm)
    hourly_rows = [_hourly_values(farm.id, obs, issued_at) for obs in _dedupe(observations)]
    _upsert(db, WeatherHourly, hourly_rows, ("farm_id", "ts"))
    touched = {_local_date(row["ts"], zone) for row in hourly_rows}
    days = _rederive(db, farm, zone, issued_at, touched)
    publish(
        "weather.daily_ready",
        {
            "db": db,
            "farm_id": farm.id,
            "from_date": min(touched) if touched else None,
        },
    )
    db.commit()
    return RefreshOut(issued_at=issued_at, hours=len(hourly_rows), days=days)


def rederive_day(db: Session, farm: Farm, day: date) -> int:
    """Re-derive one farm-local day from stored hours and publish ``weather.daily_ready``.

    Used by the nightly job; the water balance and phenology follow through their
    existing handlers. Idempotent: a second run rewrites the same rows.
    """
    days = _rederive(db, farm, _zone(farm), datetime.now(UTC), {day})
    publish("weather.daily_ready", {"db": db, "farm_id": farm.id, "from_date": day})
    db.commit()
    return days


def block_degree_days_at(db: Session, block: Block, on: date) -> Decimal | None:
    """Cumulative degree days for a block from its setting's start date through ``on``.

    Reads stored daily rows only (no fetch). None without a setting or start date,
    before the start date, or when no day in the span has both tmin and tmax.
    """
    setting = effective_gdd_setting(db, block)
    if setting is None or setting.start_date is None or on < setting.start_date:
        return None
    rows = db.scalars(
        select(WeatherDaily)
        .where(
            WeatherDaily.farm_id == block.farm_id,
            WeatherDaily.date >= setting.start_date,
            WeatherDaily.date <= on,
        )
        .order_by(WeatherDaily.date)
    ).all()
    cumulative: Decimal | None = None
    for row in rows:
        gdd = gdd_for_row(row, setting)
        if gdd is not None:
            cumulative = gdd if cumulative is None else cumulative + gdd
    return cumulative


def ensure_fresh(db: Session, farm: Farm) -> bool:
    """Refresh when data is missing or older than 60 minutes.

    Returns True when the stored data is stale because the provider failed.
    """
    latest = _latest_issued_at(db, farm.id)
    now = datetime.now(UTC)
    if latest is not None and now - latest <= STALE_AFTER:
        return False
    try:
        refresh(db, farm)
    except WeatherProviderError:
        logger.warning("open-meteo refresh failed for farm %s", farm.id)
        if _latest_issued_at(db, farm.id) is None:
            raise AppError("weather.unavailable", 503) from None
        return True
    return False


def read_now(db: Session, farm: Farm) -> NowOut:
    stale = ensure_fresh(db, farm)
    now = datetime.now(UTC)
    zone = _zone(farm)
    hour = db.scalars(
        select(WeatherHourly)
        .where(WeatherHourly.farm_id == farm.id, WeatherHourly.ts <= now)
        .order_by(WeatherHourly.ts.desc())
        .limit(1)
    ).first()
    if hour is None:
        raise AppError("weather.not_found", 404)
    today = now.astimezone(zone).date()
    start = datetime.combine(today, time.min, tzinfo=zone)
    today_hours = db.scalars(
        select(WeatherHourly).where(
            WeatherHourly.farm_id == farm.id,
            WeatherHourly.ts >= start,
            WeatherHourly.ts <= now,
        )
    ).all()
    rad_values = [row.rad_wm2 for row in today_hours if row.rad_wm2 is not None]
    return NowOut(
        temp_c=hour.temp_c,
        rh_pct=hour.rh_pct,
        wind_ms=hour.wind_ms,
        gust_ms=hour.gust_ms,
        wind_dir_deg=hour.wind_dir_deg,
        rad_wm2=hour.rad_wm2,
        dewpoint_c=hour.dewpoint_c,
        vpd_kpa=hour.vpd_kpa,
        rain_mm=_sum_decimal(row.rain_mm for row in today_hours),
        et0_mm=_sum_decimal(row.et0_mm for row in today_hours),
        rad_sum_jcm2_today=radiation_sum_jcm2(rad_values) if rad_values else None,
        ts=hour.ts,
        issued_at=_latest_issued_at(db, farm.id),
        stale=stale,
    )


def read_forecast(db: Session, farm: Farm) -> ForecastOut:
    stale = ensure_fresh(db, farm)
    now = datetime.now(UTC)
    zone = _zone(farm)
    today = now.astimezone(zone).date()
    end = today + timedelta(days=6)
    hourly = db.scalars(
        select(WeatherHourly)
        .where(WeatherHourly.farm_id == farm.id, WeatherHourly.ts > now)
        .order_by(WeatherHourly.ts)
        .limit(48)
    ).all()
    daily = db.scalars(
        select(WeatherDaily)
        .where(
            WeatherDaily.farm_id == farm.id,
            WeatherDaily.date >= today,
            WeatherDaily.date <= end,
        )
        .order_by(WeatherDaily.date)
    ).all()
    rain_prob = _rain_prob_max(db, farm, zone, today, end)
    return ForecastOut(
        issued_at=_latest_issued_at(db, farm.id),
        stale=stale,
        hourly=[_forecast_hour(row) for row in hourly],
        daily=[_forecast_day(row, rain_prob.get(row.date)) for row in daily],
    )


def read_daily(
    db: Session,
    farm: Farm,
    *,
    from_date: date | None,
    to_date: date | None,
) -> DailyOut:
    stale = ensure_fresh(db, farm)
    today = datetime.now(UTC).astimezone(_zone(farm)).date()
    stmt = select(WeatherDaily).where(
        WeatherDaily.farm_id == farm.id,
        WeatherDaily.date < today,
    )
    if from_date is not None:
        stmt = stmt.where(WeatherDaily.date >= from_date)
    if to_date is not None:
        stmt = stmt.where(WeatherDaily.date <= to_date)
    rows = db.scalars(stmt.order_by(WeatherDaily.date)).all()
    return DailyOut(
        issued_at=_latest_issued_at(db, farm.id),
        stale=stale,
        days=[_daily_out(row) for row in rows],
    )


def read_degree_days(
    db: Session,
    farm: Farm,
    crop_id: uuid.UUID,
    from_date: date | None,
    block_id: uuid.UUID | None = None,
) -> DegreeDaysOut:
    _require_crop(db, crop_id)
    setting = _setting_for_degree_days(db, farm, crop_id, block_id)
    if from_date is None:
        if setting is None or setting.start_date is None:
            raise AppError("gdd.start_date_required", 422)
        from_date = setting.start_date
    history_status = ensure_history(db, farm)
    stale = ensure_fresh(db, farm)
    rows = list(
        db.scalars(
            select(WeatherDaily)
            .where(WeatherDaily.farm_id == farm.id, WeatherDaily.date >= from_date)
            .order_by(WeatherDaily.date)
        ).all()
    )
    data_from = db.scalar(
        select(func.min(WeatherDaily.date)).where(WeatherDaily.farm_id == farm.id)
    )
    thresholds = db.get(FarmThresholds, farm.id)
    marker = None if thresholds is None else thresholds.chill_season_start
    season = None
    if marker is not None:
        season = season_start(datetime.now(UTC).astimezone(_zone(farm)).date(), marker)
    points: list[DegreeDayPoint] = []
    cumulative: Decimal | None = None
    any_gdd = False
    brief: GddSettingBrief | None = None
    if setting is None:
        points = [
            DegreeDayPoint(date=row.date, gdd=None, gdd_cum=None, is_forecast=row.is_forecast)
            for row in rows
        ]
        label = "not_enough_data"
        gdd_total = None
    else:
        brief = GddSettingBrief(
            base_c=setting.base_c,
            upper_c=setting.upper_c,
            method=setting.method,
            start_date=setting.start_date,
            override=setting.override,
        )
        for row in rows:
            gdd = gdd_for_row(row, setting)
            if gdd is None:
                points.append(
                    DegreeDayPoint(
                        date=row.date,
                        gdd=None,
                        gdd_cum=cumulative,
                        is_forecast=row.is_forecast,
                    )
                )
                continue
            cumulative = gdd if cumulative is None else cumulative + gdd
            any_gdd = True
            points.append(
                DegreeDayPoint(
                    date=row.date,
                    gdd=gdd,
                    gdd_cum=cumulative,
                    is_forecast=row.is_forecast,
                )
            )
        gdd_total = cumulative
        label = "calculated" if any_gdd else "not_enough_data"
    portions_total, portions_reason = _chill_portions_summary(db, farm, season)
    return DegreeDaysOut(
        setting=brief,
        from_date=from_date,
        data_from=data_from,
        days=points,
        gdd_total=gdd_total,
        chill=ChillOut(
            season_start=season,
            hours_total=_sum_int(row.chill_h for row in rows),
            portions_total=portions_total,
            portions_status=chill_portions_status(),
            portions_reason=portions_reason,
        ),
        frost_h_total=_sum_int(row.frost_h for row in rows),
        heat_h_total=_sum_int(row.heat_h for row in rows),
        label=label,
        issued_at=_latest_issued_at(db, farm.id),
        stale=stale,
        history_status=history_status,
    )


def history_bounds(farm: Farm, *, today: date | None = None) -> tuple[date, date]:
    """Inclusive window: 1 Jan of (year − HISTORY_YEARS) through today − 6 days.

    The end lags the archive, which trails the forecast by several days.
    ``today`` is a farm-local date.
    """
    current = today if today is not None else datetime.now(UTC).astimezone(_zone(farm)).date()
    start = date(current.year - get_settings().history_years, 1, 1)
    end = current - timedelta(days=ARCHIVE_LAG_DAYS)
    return start, end


def read_history_status(db: Session, farm: Farm) -> HistoryStatusOut:
    """Report stored archive coverage. Does not fetch."""
    span = db.execute(
        select(
            func.min(HistoryDaily.date),
            func.max(HistoryDaily.date),
            func.count(),
            func.max(HistoryDaily.fetched_at),
        ).where(HistoryDaily.farm_id == farm.id)
    ).one()
    first, last, days, fetched_at = span
    count = int(days or 0)
    if _history_inflight(farm.id):
        status = "loading"
    elif count == 0:
        status = "empty"
    else:
        status = "ready"
    return HistoryStatusOut(
        years=history_years(db, farm),
        from_date=first,
        to_date=last,
        days=count,
        last_fetched_at=fetched_at,
        status=status,
    )


def history_years(db: Session, farm: Farm) -> list[int]:
    """Calendar years with at least 360 stored days."""
    year = func.extract("year", HistoryDaily.date)
    counted = db.execute(
        select(year, func.count())
        .where(HistoryDaily.farm_id == farm.id)
        .group_by(year)
        .order_by(year)
    ).all()
    return [int(value) for value, count in counted if int(count) >= COMPLETE_YEAR_DAYS]


def history_average(db: Session, farm: Farm, month_day: date) -> CalendarDayAverage:
    """Average stored tmin and tmax for one calendar day.

    ``month_day`` supplies the month and day. 29 February uses 28 February
    in non-leap years.
    """
    stored = db.scalars(select(HistoryDaily).where(HistoryDaily.farm_id == farm.id)).all()
    rows = [CalendarDayTemps(day=row.date, tmin_c=row.tmin_c, tmax_c=row.tmax_c) for row in stored]
    return average_by_calendar_day(rows, month_day.month, month_day.day)


def history_backfill(db: Session, farm: Farm) -> HistoryStatusOut:
    """Upsert missing archive days for this farm. A second call fetches nothing new."""
    with _farm_lock(farm.id):
        _set_holder(farm.id, threading.get_ident())
        try:
            _fill_history(db, farm)
        finally:
            _set_holder(farm.id, None)
    return read_history_status(db, farm)


def ensure_history(db: Session, farm: Farm) -> str:
    """Backfill when the farm has no history.

    Degree-day reads call this. Later phenology reads should call it too (T16b).
    The wait is short. If the fetch is still running, the status is ``loading``
    and the fetch continues.
    """
    if _history_inflight(farm.id):
        _join_history(farm.id)
        db.expire_all()
        return read_history_status(db, farm).status
    if _history_count(db, farm.id) > 0:
        return "ready"
    _start_history(farm.id)
    _join_history(farm.id)
    db.expire_all()
    return read_history_status(db, farm).status


def read_thresholds(db: Session, farm: Farm) -> ThresholdsOut:
    row = db.get(FarmThresholds, farm.id)
    if row is None:
        return ThresholdsOut(
            frost_c=None,
            heat_c=None,
            vpd_limit_kpa=None,
            chill_season_start=None,
        )
    return _thresholds_out(row)


def write_thresholds(db: Session, farm: Farm, body: ThresholdsIn) -> ThresholdsOut:
    row = apply_thresholds(db, farm, body)
    db.commit()
    db.refresh(row)
    return _thresholds_out(row)


def apply_thresholds(db: Session, farm: Farm, body: ThresholdsIn) -> FarmThresholds:
    """Write the farm thresholds and re-derive, inside the caller's transaction (no commit)."""
    _validate_thresholds(body)
    row = db.get(FarmThresholds, farm.id)
    if row is None:
        row = FarmThresholds(farm_id=farm.id)
        db.add(row)
    row.frost_c = body.frost_c
    row.heat_c = body.heat_c
    row.vpd_limit_kpa = body.vpd_limit_kpa
    row.chill_season_start = body.chill_season_start
    db.flush()
    _rederive(db, farm, _zone(farm), datetime.now(UTC), None)
    publish("weather.daily_ready", {"db": db, "farm_id": farm.id, "from_date": None})
    return row


def read_gdd_settings(db: Session, farm: Farm) -> list[GddSettingListItem]:
    rows = db.execute(
        select(GddSetting, Crop)
        .join(Crop, Crop.id == GddSetting.crop_id)
        .where(GddSetting.farm_id == farm.id)
        .order_by(Crop.sort, Crop.code)
    ).all()
    return [
        GddSettingListItem(
            crop_id=crop.id,
            code=crop.code,
            name=LocalizedName(fr=crop.name_fr, ar=crop.name_ar, en=crop.name_en),
            base_c=setting.base_c,
            upper_c=setting.upper_c,
            method=setting.method,
            start_date=setting.start_date,
        )
        for setting, crop in rows
    ]


def read_gdd_setting(db: Session, farm: Farm, crop_id: uuid.UUID) -> GddSettingOut:
    _require_crop(db, crop_id)
    row = _gdd_row(db, farm.id, crop_id)
    if row is None:
        return GddSettingOut(
            crop_id=crop_id, base_c=None, upper_c=None, method=None, start_date=None
        )
    return GddSettingOut(
        crop_id=crop_id,
        base_c=row.base_c,
        upper_c=row.upper_c,
        method=row.method,
        start_date=row.start_date,
    )


def write_gdd_setting(
    db: Session,
    farm: Farm,
    crop_id: uuid.UUID,
    body: GddSettingIn,
) -> GddSettingOut:
    _require_crop(db, crop_id)
    _validate_gdd(body)
    row = _gdd_row(db, farm.id, crop_id)
    if row is None:
        row = GddSetting(
            farm_id=farm.id,
            crop_id=crop_id,
            base_c=body.base_c,
            upper_c=body.upper_c,
            method=body.method,
            start_date=body.start_date,
        )
        db.add(row)
    else:
        row.base_c = body.base_c
        row.upper_c = body.upper_c
        row.method = body.method
        row.start_date = body.start_date
    db.flush()
    from app.modules.phenology.service import recompute_crop

    recompute_crop(db, farm.id, crop_id)
    db.commit()
    db.refresh(row)
    return GddSettingOut(
        crop_id=crop_id,
        base_c=row.base_c,
        upper_c=row.upper_c,
        method=row.method,
        start_date=row.start_date,
    )


def effective_gdd_setting(db: Session, block: Block) -> EffectiveGddSetting | None:
    """Block override if present, else the crop setting of the block's crop, else none."""
    override = _block_gdd_row(db, block)
    if override is not None:
        return _effective_from_block(override)
    if block.crop_id is None:
        return None
    crop = _gdd_row(db, block.farm_id, block.crop_id)
    if crop is None:
        return None
    return EffectiveGddSetting(
        base_c=crop.base_c,
        upper_c=crop.upper_c,
        method=crop.method,
        start_date=crop.start_date,
        override=False,
    )


def read_block_gdd_setting(db: Session, block: Block) -> BlockGddSettingOut:
    row = _block_gdd_row(db, block)
    if row is None:
        return BlockGddSettingOut(
            block_id=block.id,
            base_c=None,
            upper_c=None,
            method=None,
            start_date=None,
            version=None,
        )
    return _block_gdd_out(row)


def write_block_gdd_setting(db: Session, block: Block, body: GddSettingIn) -> BlockGddSettingOut:
    _validate_gdd(body)
    row = _block_gdd_row(db, block)
    if row is None:
        row = GddSettingBlock(
            farm_id=block.farm_id,
            block_id=block.id,
            base_c=body.base_c,
            upper_c=body.upper_c,
            method=body.method,
            start_date=body.start_date,
            version=1,
        )
        db.add(row)
    else:
        row.base_c = body.base_c
        row.upper_c = body.upper_c
        row.method = body.method
        row.start_date = body.start_date
        row.version += 1
    db.flush()
    from app.modules.phenology.service import recompute_block_seasons

    recompute_block_seasons(db, block.id)
    db.commit()
    db.refresh(row)
    return _block_gdd_out(row)


def delete_block_gdd_setting(db: Session, block: Block) -> None:
    row = _block_gdd_row(db, block)
    if row is None:
        raise AppError("gdd.block_setting_not_found", 404)
    db.delete(row)
    db.flush()
    from app.modules.phenology.service import recompute_block_seasons

    recompute_block_seasons(db, block.id)
    db.commit()


def season_start(today: date, marker: date) -> date:
    """Most recent month-day of ``marker`` on or before ``today``.

    The stored year is ignored. 29 February falls back to 28 February when the
    target year is not a leap year.
    """

    def on_year(year: int) -> date:
        try:
            return date(year, marker.month, marker.day)
        except ValueError:
            return date(year, 2, 28)

    this_year = on_year(today.year)
    if this_year <= today:
        return this_year
    return on_year(today.year - 1)


def _validate_thresholds(body: ThresholdsIn) -> None:
    fields: dict[str, str] = {}
    if body.frost_c is not None and _outside(body.frost_c, _FROST_MIN, _FROST_MAX):
        fields["frost_c"] = "weather.frost_c_out_of_range"
    if body.heat_c is not None and _outside(body.heat_c, _HEAT_MIN, _HEAT_MAX):
        fields["heat_c"] = "weather.heat_c_out_of_range"
    if body.vpd_limit_kpa is not None and _outside(body.vpd_limit_kpa, _VPD_MIN, _VPD_MAX):
        fields["vpd_limit_kpa"] = "weather.vpd_limit_kpa_out_of_range"
    if fields:
        raise AppError("validation_error", 422, fields)


def _validate_gdd(body: GddSettingIn) -> None:
    fields: dict[str, str] = {}
    if _outside(body.base_c, _BASE_MIN, _BASE_MAX):
        fields["base_c"] = "gdd.base_out_of_range"
    if body.upper_c is not None and body.upper_c <= body.base_c:
        fields["upper_c"] = "gdd.upper_not_above_base"
    elif body.upper_c is not None and body.upper_c > _UPPER_MAX:
        fields["upper_c"] = "gdd.upper_out_of_range"
    if fields:
        raise AppError("validation_error", 422, fields)


def _outside(value: Decimal, low: Decimal, high: Decimal) -> bool:
    return value < low or value > high


def _require_crop(db: Session, crop_id: uuid.UUID) -> Crop:
    crop = db.get(Crop, crop_id)
    if crop is None:
        raise AppError("catalog.crop_not_found", 404)
    return crop


def _gdd_row(db: Session, farm_id: uuid.UUID, crop_id: uuid.UUID) -> GddSetting | None:
    return db.scalar(
        select(GddSetting).where(GddSetting.farm_id == farm_id, GddSetting.crop_id == crop_id)
    )


def _block_gdd_row(db: Session, block: Block) -> GddSettingBlock | None:
    return db.scalar(
        select(GddSettingBlock).where(
            GddSettingBlock.block_id == block.id,
            GddSettingBlock.farm_id == block.farm_id,
        )
    )


def _effective_from_block(row: GddSettingBlock) -> EffectiveGddSetting:
    return EffectiveGddSetting(
        base_c=row.base_c,
        upper_c=row.upper_c,
        method=row.method,
        start_date=row.start_date,
        override=True,
    )


def _block_gdd_out(row: GddSettingBlock) -> BlockGddSettingOut:
    return BlockGddSettingOut(
        block_id=row.block_id,
        base_c=row.base_c,
        upper_c=row.upper_c,
        method=row.method,
        start_date=row.start_date,
        version=row.version,
    )


def _setting_for_degree_days(
    db: Session,
    farm: Farm,
    crop_id: uuid.UUID,
    block_id: uuid.UUID | None,
) -> EffectiveGddSetting | None:
    if block_id is None:
        row = _gdd_row(db, farm.id, crop_id)
        if row is None:
            return None
        return EffectiveGddSetting(
            base_c=row.base_c,
            upper_c=row.upper_c,
            method=row.method,
            start_date=row.start_date,
            override=False,
        )
    block = db.get(Block, block_id)
    if block is None or block.farm_id != farm.id:
        raise AppError("block.not_found", 404)
    if block.crop_id is not None and block.crop_id != crop_id:
        raise AppError("block.not_found", 404)
    return effective_gdd_setting(db, block)


def gdd_for_row(row: WeatherDaily, setting: EffectiveGddSetting) -> Decimal | None:
    """Degree days of one stored day with the method the setting names; None without tmin/tmax."""
    if row.tmin_c is None or row.tmax_c is None:
        return None
    if setting.method == GddMethod.single_sine:
        return gdd_single_sine(row.tmax_c, row.tmin_c, setting.base_c, setting.upper_c)
    return gdd_average(row.tmax_c, row.tmin_c, setting.base_c, setting.upper_c)


def _zone(farm: Farm) -> ZoneInfo:
    return ZoneInfo(farm.timezone)


def _local_date(ts: datetime, zone: ZoneInfo) -> date:
    aware = ts if ts.tzinfo is not None else ts.replace(tzinfo=UTC)
    return aware.astimezone(zone).date()


def _dedupe(observations: Sequence[HourlyObservation]) -> list[HourlyObservation]:
    by_ts: dict[datetime, HourlyObservation] = {}
    for obs in observations:
        stamp = obs.ts if obs.ts.tzinfo is not None else obs.ts.replace(tzinfo=UTC)
        by_ts[stamp.astimezone(UTC)] = obs
    return [by_ts[stamp] for stamp in sorted(by_ts)]


def _psychrometric(
    temp_c: Decimal | None,
    rh_pct: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    if temp_c is None or rh_pct is None or rh_pct <= 0 or rh_pct > 100:
        return None, None
    try:
        return dewpoint_c(temp_c, rh_pct), vpd_kpa(temp_c, rh_pct)
    except (InvalidOperation, ZeroDivisionError):
        return None, None


def _hourly_values(
    farm_id: uuid.UUID,
    obs: HourlyObservation,
    issued_at: datetime,
) -> dict[str, object]:
    dewpoint, vpd = _psychrometric(obs.temp_c, obs.rh_pct)
    return {
        "farm_id": farm_id,
        "ts": obs.ts,
        "temp_c": obs.temp_c,
        "rh_pct": obs.rh_pct,
        "rain_mm": obs.rain_mm,
        "rain_prob_pct": obs.rain_prob_pct,
        "wind_ms": obs.wind_ms,
        "gust_ms": obs.gust_ms,
        "wind_dir_deg": obs.wind_dir_deg,
        "rad_wm2": obs.rad_wm2,
        "et0_mm": obs.et0_mm,
        "dewpoint_c": dewpoint,
        "vpd_kpa": vpd,
        "is_forecast": obs.ts > issued_at,
        "source": SOURCE,
        "issued_at": issued_at,
    }


def _rederive(
    db: Session,
    farm: Farm,
    zone: ZoneInfo,
    now: datetime,
    only_dates: set[date] | None,
) -> int:
    hours = list(
        db.scalars(
            select(WeatherHourly).where(WeatherHourly.farm_id == farm.id).order_by(WeatherHourly.ts)
        ).all()
    )
    grouped: dict[date, list[WeatherHourly]] = {}
    for hour in hours:
        day = _local_date(hour.ts, zone)
        if only_dates is not None and day not in only_dates:
            continue
        grouped.setdefault(day, []).append(hour)
    if not grouped:
        return 0
    thresholds = db.get(FarmThresholds, farm.id)
    today = now.astimezone(zone).date()
    marker = None if thresholds is None else thresholds.chill_season_start
    season = None if marker is None else season_start(today, marker)
    rows = [
        _daily_values(farm.id, day, day_hours, thresholds, today, season)
        for day, day_hours in sorted(grouped.items())
    ]
    _upsert(db, WeatherDaily, rows, ("farm_id", "date"))
    _write_chill_portions(db, farm, zone, season)
    return len(rows)


def _daily_values(
    farm_id: uuid.UUID,
    day: date,
    day_hours: Sequence[WeatherHourly],
    thresholds: FarmThresholds | None,
    today: date,
    season: date | None,
) -> dict[str, object]:
    temps = [hour.temp_c for hour in day_hours if hour.temp_c is not None]
    rh_values = [hour.rh_pct for hour in day_hours if hour.rh_pct is not None]
    rains = [hour.rain_mm for hour in day_hours if hour.rain_mm is not None]
    et0_values = [hour.et0_mm for hour in day_hours if hour.et0_mm is not None]
    vpds = [hour.vpd_kpa for hour in day_hours if hour.vpd_kpa is not None]
    frost_c = None if thresholds is None else thresholds.frost_c
    heat_c = None if thresholds is None else thresholds.heat_c
    frost_h = None if frost_c is None else count_hours_at_or_below(temps, frost_c)
    heat_h = None if heat_c is None else count_hours_at_or_above(temps, heat_c)
    chill_h = chill_hours(temps) if season is not None and day >= season else None
    is_forecast = day >= today
    payload = {
        "date": day.isoformat(),
        "frost_c": frost_c,
        "heat_c": heat_c,
        "chill_active": chill_h is not None,
        "is_forecast": is_forecast,
        "hours": [
            {
                "ts": hour.ts.isoformat(),
                "temp_c": hour.temp_c,
                "rh_pct": hour.rh_pct,
                "rain_mm": hour.rain_mm,
                "et0_mm": hour.et0_mm,
                "vpd_kpa": hour.vpd_kpa,
            }
            for hour in day_hours
        ],
    }
    return {
        "farm_id": farm_id,
        "date": day,
        "tmin_c": min(temps) if temps else None,
        "tmax_c": max(temps) if temps else None,
        "tmean_c": sum(temps, Decimal(0)) / Decimal(len(temps)) if temps else None,
        "rh_min": min(rh_values) if rh_values else None,
        "rh_max": max(rh_values) if rh_values else None,
        "rain_mm": sum(rains, Decimal(0)) if rains else None,
        "et0_mm": sum(et0_values, Decimal(0)) if et0_values else None,
        "vpd_max_kpa": max(vpds) if vpds else None,
        "frost_h": frost_h,
        "heat_h": heat_h,
        "chill_h": chill_h,
        "chill_portions": None,
        "hours_count": len(day_hours),
        "is_forecast": is_forecast,
        "source": SOURCE,
        "inputs_hash": _inputs_hash(payload),
    }


def _write_chill_portions(
    db: Session,
    farm: Farm,
    zone: ZoneInfo,
    season: date | None,
) -> None:
    """Accumulate Dynamic-model portions hour by hour from the chill season start.

    Forecast hours are included. Portions are never estimated from daily
    temperatures. When stored hourly rows do not reach back to the season
    start (retention is 92 days), every season day stays null.
    """
    if season is None:
        db.execute(
            update(WeatherDaily).where(WeatherDaily.farm_id == farm.id).values(chill_portions=None)
        )
        return
    season_begin = datetime.combine(season, time.min, tzinfo=zone)
    earliest = db.scalar(select(func.min(WeatherHourly.ts)).where(WeatherHourly.farm_id == farm.id))
    season_days = list(
        db.scalars(
            select(WeatherDaily)
            .where(WeatherDaily.farm_id == farm.id, WeatherDaily.date >= season)
            .order_by(WeatherDaily.date)
        ).all()
    )
    if earliest is None or earliest.astimezone(zone) > season_begin:
        for day_row in season_days:
            day_row.chill_portions = None
        db.flush()
        return
    hours = list(
        db.scalars(
            select(WeatherHourly)
            .where(
                WeatherHourly.farm_id == farm.id,
                WeatherHourly.ts >= season_begin,
                WeatherHourly.temp_c.is_not(None),
            )
            .order_by(WeatherHourly.ts)
        ).all()
    )
    if not hours:
        for day_row in season_days:
            day_row.chill_portions = None
        db.flush()
        return
    temps = [hour.temp_c for hour in hours if hour.temp_c is not None]
    cumulative = chill_portions(temps)
    end_cum: dict[date, Decimal] = {}
    for hour, total in zip(hours, cumulative, strict=True):
        end_cum[_local_date(hour.ts, zone)] = total
    by_day: dict[date, Decimal] = {}
    previous = Decimal(0)
    for day in sorted(end_cum):
        by_day[day] = end_cum[day] - previous
        previous = end_cum[day]
    for day_row in season_days:
        day_row.chill_portions = by_day.get(day_row.date, Decimal(0))
    db.flush()


def chill_portions_status() -> Literal["calculated_unverified", "calculated"]:
    """Source label of chill portions (D-065): calculated once the chillR reference passes."""
    if _CHILL_PORTIONS_REFERENCE.is_file():
        return "calculated"
    return "calculated_unverified"


def chill_portions_to_date(db: Session, farm: Farm, today: date) -> Decimal | None:
    """Σ stored daily chill portions from the chill-season start through ``today`` (D-065).

    None without a season start, without stored days, or when a day lacks portions.
    Forecast days after ``today`` are not counted.
    """
    thresholds = db.get(FarmThresholds, farm.id)
    if thresholds is None or thresholds.chill_season_start is None:
        return None
    season = season_start(today, thresholds.chill_season_start)
    values = list(
        db.scalars(
            select(WeatherDaily.chill_portions).where(
                WeatherDaily.farm_id == farm.id,
                WeatherDaily.date >= season,
                WeatherDaily.date <= today,
            )
        ).all()
    )
    if not values or any(value is None for value in values):
        return None
    return sum((value for value in values if value is not None), Decimal(0))


def _chill_portions_summary(
    db: Session,
    farm: Farm,
    season: date | None,
) -> tuple[Decimal | None, str | None]:
    if season is None:
        return None, None
    values = list(
        db.scalars(
            select(WeatherDaily.chill_portions).where(
                WeatherDaily.farm_id == farm.id,
                WeatherDaily.date >= season,
            )
        ).all()
    )
    if not values:
        return None, None
    if any(value is None for value in values):
        return None, "weather.hourly_not_available"
    return sum(values, Decimal(0)), None


def _fill_history(db: Session, farm: Farm) -> None:
    latitude, longitude = read_lat_lon(db, farm)
    if latitude is None or longitude is None:
        raise AppError("weather.location_required", 422)
    start, end = history_bounds(farm)
    if end < start:
        return
    present = set(
        db.scalars(
            select(HistoryDaily.date).where(
                HistoryDaily.farm_id == farm.id,
                HistoryDaily.date >= start,
                HistoryDaily.date <= end,
            )
        ).all()
    )
    for gap_start, gap_end in _missing_ranges(start, end, present):
        for chunk_start, chunk_end in year_chunks(gap_start, gap_end):
            fetched = fetch_archive(
                latitude,
                longitude,
                chunk_start,
                chunk_end,
                farm.timezone,
            )
            fetched_at = datetime.now(UTC)
            rows = [
                _history_row(farm.id, day, fetched_at)
                for day in _archive_in_span(fetched, chunk_start, chunk_end)
            ]
            _upsert(db, HistoryDaily, rows, ("farm_id", "date"))
            db.commit()


def _history_row(farm_id: uuid.UUID, day: ArchiveDay, fetched_at: datetime) -> dict[str, object]:
    return {
        "farm_id": farm_id,
        "date": day.day,
        "tmin_c": day.tmin_c,
        "tmax_c": day.tmax_c,
        "rain_mm": day.rain_mm,
        "et0_mm": day.et0_mm,
        "source": SOURCE,
        "fetched_at": fetched_at,
    }


def _archive_in_span(days: Sequence[ArchiveDay], start: date, end: date) -> list[ArchiveDay]:
    by_day: dict[date, ArchiveDay] = {}
    for day in days:
        if start <= day.day <= end:
            by_day[day.day] = day
    return [by_day[key] for key in sorted(by_day)]


def _missing_ranges(start: date, end: date, present: set[date]) -> list[tuple[date, date]]:
    ranges: list[tuple[date, date]] = []
    gap_start: date | None = None
    day = start
    while day <= end:
        if day not in present:
            if gap_start is None:
                gap_start = day
        elif gap_start is not None:
            ranges.append((gap_start, day - timedelta(days=1)))
            gap_start = None
        day += timedelta(days=1)
    if gap_start is not None:
        ranges.append((gap_start, end))
    return ranges


def _history_count(db: Session, farm_id: uuid.UUID) -> int:
    counted = db.scalar(
        select(func.count()).select_from(HistoryDaily).where(HistoryDaily.farm_id == farm_id)
    )
    return int(counted or 0)


def _farm_lock(farm_id: uuid.UUID) -> threading.Lock:
    with _state_guard:
        lock = _farm_locks.get(farm_id)
        if lock is None:
            lock = threading.Lock()
            _farm_locks[farm_id] = lock
        return lock


def _set_holder(farm_id: uuid.UUID, ident: int | None) -> None:
    with _state_guard:
        if ident is None:
            _holders.pop(farm_id, None)
        else:
            _holders[farm_id] = ident


def _history_inflight(farm_id: uuid.UUID) -> bool:
    with _state_guard:
        holder = _holders.get(farm_id)
    return holder is not None and holder != threading.get_ident()


def _start_history(farm_id: uuid.UUID) -> None:
    with _state_guard:
        current = _jobs.get(farm_id)
        if current is not None and current.is_alive():
            return
        thread = threading.Thread(
            target=_history_worker,
            args=(farm_id,),
            name=f"history-{farm_id}",
            daemon=True,
        )
        _jobs[farm_id] = thread
        thread.start()


def _join_history(farm_id: uuid.UUID) -> None:
    thread = _jobs.get(farm_id)
    if thread is not None:
        thread.join(HISTORY_ENSURE_TIMEOUT_S)


def _history_worker(farm_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        farm = db.get(Farm, farm_id)
        if farm is None:
            return
        try:
            history_backfill(db, farm)
        except (WeatherProviderError, AppError):
            logger.warning("open-meteo archive backfill failed for farm %s", farm_id)
            db.rollback()
    finally:
        db.close()


def _upsert(
    db: Session,
    model: type[WeatherHourly] | type[WeatherDaily] | type[HistoryDaily],
    rows: list[dict[str, object]],
    pk: tuple[str, ...],
) -> None:
    if not rows:
        return
    table = model.__table__
    for start in range(0, len(rows), _UPSERT_CHUNK):
        chunk = rows[start : start + _UPSERT_CHUNK]
        stmt = insert(model).values(chunk)
        excluded = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c[name] for name in pk],
            set_={name: getattr(excluded, name) for name in chunk[0] if name not in pk},
        )
        db.execute(stmt)


def _latest_issued_at(db: Session, farm_id: uuid.UUID) -> datetime | None:
    return db.scalar(
        select(func.max(WeatherHourly.issued_at)).where(WeatherHourly.farm_id == farm_id)
    )


def _rain_prob_max(
    db: Session,
    farm: Farm,
    zone: ZoneInfo,
    start: date,
    end: date,
) -> dict[date, Decimal]:
    start_utc = datetime.combine(start, time.min, tzinfo=zone)
    end_utc = datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone)
    hours = db.scalars(
        select(WeatherHourly).where(
            WeatherHourly.farm_id == farm.id,
            WeatherHourly.ts >= start_utc,
            WeatherHourly.ts < end_utc,
        )
    ).all()
    grouped: dict[date, list[Decimal]] = {}
    for hour in hours:
        if hour.rain_prob_pct is None:
            continue
        grouped.setdefault(_local_date(hour.ts, zone), []).append(hour.rain_prob_pct)
    return {day: max(values) for day, values in grouped.items()}


def _forecast_hour(row: WeatherHourly) -> ForecastHourOut:
    return ForecastHourOut(
        ts=row.ts,
        temp_c=row.temp_c,
        rh_pct=row.rh_pct,
        rain_mm=row.rain_mm,
        rain_prob_pct=row.rain_prob_pct,
        wind_ms=row.wind_ms,
        gust_ms=row.gust_ms,
        wind_dir_deg=row.wind_dir_deg,
        rad_wm2=row.rad_wm2,
        et0_mm=row.et0_mm,
        dewpoint_c=row.dewpoint_c,
        vpd_kpa=row.vpd_kpa,
        is_forecast=row.is_forecast,
        source=row.source,
    )


def _forecast_day(row: WeatherDaily, rain_prob_pct: Decimal | None) -> ForecastDayOut:
    return ForecastDayOut(
        date=row.date,
        tmin_c=row.tmin_c,
        tmax_c=row.tmax_c,
        rain_mm=row.rain_mm,
        rain_prob_pct=rain_prob_pct,
        et0_mm=row.et0_mm,
        frost_h=row.frost_h,
        heat_h=row.heat_h,
        is_forecast=row.is_forecast,
        source=row.source,
    )


def _daily_out(row: WeatherDaily) -> DailyRowOut:
    return DailyRowOut(
        date=row.date,
        tmin_c=row.tmin_c,
        tmax_c=row.tmax_c,
        tmean_c=row.tmean_c,
        rh_min=row.rh_min,
        rh_max=row.rh_max,
        rain_mm=row.rain_mm,
        et0_mm=row.et0_mm,
        vpd_max_kpa=row.vpd_max_kpa,
        frost_h=row.frost_h,
        heat_h=row.heat_h,
        chill_h=row.chill_h,
        hours_count=row.hours_count,
        is_forecast=row.is_forecast,
        source=row.source,
    )


def _thresholds_out(row: FarmThresholds) -> ThresholdsOut:
    return ThresholdsOut(
        frost_c=row.frost_c,
        heat_c=row.heat_c,
        vpd_limit_kpa=row.vpd_limit_kpa,
        chill_season_start=row.chill_season_start,
    )


def _sum_decimal(values: Iterable[Decimal | None]) -> Decimal | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present, Decimal(0))


def _sum_int(values: Iterable[int | None]) -> int | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present)


def _jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _inputs_hash(payload: dict[str, object]) -> str:
    encoded = json.dumps(_jsonable(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
