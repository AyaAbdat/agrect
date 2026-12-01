"""Hourly weather series: stored values only, recorded vs forecast stats, errors, scoping."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.weather.hourly import series_stats
from app.modules.weather.models import WeatherHourly
from tests.test_operations_api import _owner
from tests.vectors import D

ZONE = ZoneInfo("Africa/Algiers")


def test_series_stats() -> None:
    stats = series_stats([D("2"), D("4"), D("9")])
    assert (stats.count, stats.min, stats.max, stats.mean) == (3, D("2"), D("9"), D("5"))
    assert series_stats([]).mean is None


def test_hourly_series(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "hourly@agrect.app")
    day = datetime(2026, 4, 10, tzinfo=ZONE)
    issued = datetime(2026, 4, 10, tzinfo=UTC)
    for hour, temp, forecast in ((6, "4", False), (12, "18", False), (18, "11", True)):
        db.add(
            WeatherHourly(
                farm_id=farm.id,
                ts=day + timedelta(hours=hour),
                temp_c=Decimal(temp),
                is_forecast=forecast,
                source="estimated",
                issued_at=issued,
            )
        )
    db.add(
        WeatherHourly(
            farm_id=farm.id,
            ts=day + timedelta(days=1, hours=1),
            temp_c=Decimal("7"),
            is_forecast=True,
            source="estimated",
            issued_at=issued,
        )
    )
    db.commit()
    base = f"/v1/farms/{farm.id}/weather/hourly"

    body = client.get(f"{base}?parameter=temp_c&from=2026-04-10&to=2026-04-10", headers=headers)
    assert body.status_code == 200, body.text
    data = body.json()
    assert data["unit"] == "degc"
    assert len(data["points"]) == 3  # the next day's point is outside the range
    assert data["recorded"]["count"] == 2
    assert D(data["recorded"]["mean"]) == D("11")
    assert D(data["forecast"]["max"]) == D("11")
    empty = client.get(f"{base}?parameter=rh_pct&from=2026-04-10&to=2026-04-10", headers=headers)
    assert empty.json()["points"] == [] and empty.json()["recorded"]["mean"] is None

    unknown = client.get(f"{base}?parameter=snow&from=2026-04-10", headers=headers)
    assert unknown.json()["fields"]["parameter"] == "weather.parameter_unknown"
    backwards = client.get(
        f"{base}?parameter=temp_c&from=2026-04-10&to=2026-04-01", headers=headers
    )
    assert backwards.json()["fields"]["to"] == "weather.range_invalid"
    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-hourly@agrect.app")
    assert client.get(f"{base}?parameter=temp_c", headers=other_headers).status_code == 404
