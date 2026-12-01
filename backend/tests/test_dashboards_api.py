"""Dashboards: metric list, daily series of stored values, saved charts."""

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.soilwater.models import IrrigationEvent, IrrigationSource
from app.modules.weather.models import WeatherDaily
from app.modules.weather.service import chill_portions_status
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import _harvest, _irrigate
from tests.test_week_review_api import _balance, _crop_setting, _weather
from tests.vectors import D

ZONE = ZoneInfo("Africa/Algiers")
DAY1, DAY2, DAY3 = date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)
RANGE = {"from": "2026-06-01", "to": "2026-06-03"}


def _points(body: dict[str, object]) -> list[tuple[str, Decimal, str]]:
    points: list[dict[str, str]] = body["points"]  # type: ignore[assignment]
    return [(p["date"], D(str(p["value"])), p["source"]) for p in points]


def _series(client: TestClient, farm: Farm, headers: dict[str, str], **params: str):
    return client.get(f"/v1/farms/{farm.id}/series", headers=headers, params=params)


def test_metric_list(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "series-list@agrect.app")
    response = client.get(f"/v1/farms/{farm.id}/series/metrics", headers=headers)
    assert response.status_code == 200, response.text
    metrics = {row["code"]: row for row in response.json()}
    assert set(metrics) == {
        "tmin",
        "tmax",
        "tmean",
        "rain",
        "et0",
        "vpd",
        "frost_hours",
        "heat_hours",
        "gdd_day",
        "gdd_cumulative",
        "chill",
        "water_left_mm",
        "depletion_mm",
        "crop_water_use_mm",
        "applied_mm",
        "kg",
        "pest_count",
    }
    assert metrics["tmin"] == {
        "code": "tmin",
        "group": "weather",
        "unit": "degc",
        "scope": "farm",
        "available": True,
    }
    assert metrics["gdd_cumulative"]["scope"] == "block"
    assert metrics["chill"]["scope"] == "farm"
    assert metrics["water_left_mm"]["group"] == "soil_water"
    assert metrics["applied_mm"]["group"] == "irrigation"
    assert metrics["kg"]["group"] == "harvest"
    assert metrics["pest_count"]["group"] == "pests"
    assert metrics["pest_count"]["available"] is False
    assert [code for code, row in metrics.items() if not row["available"]] == ["pest_count"]


def test_weather_series_stored_values_only(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "series-w@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    _crop_setting(db, farm, DAY1)
    # Day 2 has no stored row; day 3 has a row without tmin.
    _weather(db, farm, DAY1, tmax="25", rain="1.5", frost=2)
    _weather(db, farm, DAY3, tmax="27", rain="0", frost=0)
    db.commit()
    row3 = db.get(WeatherDaily, (farm.id, DAY3))
    assert row3 is not None
    row3.tmin_c = None
    row3.chill_portions = None
    db.commit()

    tmax = _series(client, farm, headers, metric="tmax", **RANGE)
    assert tmax.status_code == 200, tmax.text
    body = tmax.json()
    assert body["metric"] == "tmax"
    assert body["unit"] == "degc"
    assert body["block_id"] is None
    assert _points(body) == [
        ("2026-06-01", D("25"), "estimated"),
        ("2026-06-03", D("27"), "estimated"),
    ]

    tmin = _series(client, farm, headers, metric="tmin", **RANGE).json()
    assert _points(tmin) == [("2026-06-01", D("5"), "estimated")]
    rain = _series(client, farm, headers, metric="rain", **RANGE).json()
    assert _points(rain) == [
        ("2026-06-01", D("1.5"), "estimated"),
        ("2026-06-03", D("0"), "estimated"),
    ]
    frost = _series(client, farm, headers, metric="frost_hours", **RANGE).json()
    assert _points(frost) == [
        ("2026-06-01", D("2"), "calculated"),
        ("2026-06-03", D("0"), "calculated"),
    ]
    # No stored ET0 or tmean on these rows: no points, never zeros.
    assert _series(client, farm, headers, metric="et0", **RANGE).json()["points"] == []
    assert _series(client, farm, headers, metric="tmean", **RANGE).json()["points"] == []

    # Degree days with the block's setting: (25 + 5) / 2 − 10 = 5 on day 1; day 3 has no tmin.
    gdd_day = _series(client, farm, headers, metric="gdd_day", block_id=block_id, **RANGE).json()
    assert gdd_day["block_id"] == block_id
    assert _points(gdd_day) == [("2026-06-01", D("5"), "calculated")]
    cumulative = _series(
        client, farm, headers, metric="gdd_cumulative", block_id=block_id, **RANGE
    ).json()
    assert _points(cumulative) == [("2026-06-01", D("5"), "calculated")]
    day3 = {"from": "2026-06-03", "to": "2026-06-03"}
    later = _series(
        client, farm, headers, metric="gdd_cumulative", block_id=block_id, **day3
    ).json()
    assert later["points"] == []  # day 3 has no degree days: absent, the total is not repeated

    chill = _series(client, farm, headers, metric="chill", block_id=block_id, **RANGE).json()
    assert _points(chill) == [("2026-06-01", D("0.5"), chill_portions_status())]


def test_chill_is_a_farm_series(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "series-chill@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    _weather(db, farm, DAY1, tmax="25", rain="0", frost=0)
    db.commit()
    expected = [("2026-06-01", D("0.5"), chill_portions_status())]

    farm_wide = _series(client, farm, headers, metric="chill", **RANGE)
    assert farm_wide.status_code == 200, farm_wide.text
    assert farm_wide.json()["block_id"] is None
    assert _points(farm_wide.json()) == expected
    # A block_id is still accepted (older clients and saved charts) and gives the same values.
    with_block = _series(client, farm, headers, metric="chill", block_id=block_id, **RANGE)
    assert with_block.status_code == 200, with_block.text
    assert _points(with_block.json()) == expected

    chart = client.post(
        f"/v1/farms/{farm.id}/dashboard-charts",
        headers=headers,
        json={"title": "Chill", "series": [{"metric": "chill"}], "range": {"preset": "season"}},
    )
    assert chart.status_code == 201, chart.text
    assert chart.json()["series"] == [{"metric": "chill", "block_id": None}]


def test_block_series_soil_water_irrigation_harvest(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "series-b@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    _balance(db, farm, block_id, DAY1, etc="4.2", depletion="30", soon=False)
    _balance(db, farm, block_id, DAY3, etc="5", depletion="40", soon=True)
    valve = _valve_ids(db, block_id)[0]
    _irrigate(db, farm, user, block_id, valve, DAY1)
    _irrigate(db, farm, user, block_id, valve, DAY1)
    _irrigate(db, farm, user, block_id, valve, DAY3)
    _harvest(db, farm, user, block_id, DAY2, 1, "100")
    _harvest(db, farm, user, block_id, DAY2, 2, "50.5")
    db.commit()
    measured = db.scalars(
        select(IrrigationEvent).where(
            IrrigationEvent.block_id == block_id,
            IrrigationEvent.start_at
            >= datetime.combine(DAY3, time(0), tzinfo=ZONE).astimezone(UTC),
        )
    ).one()
    measured.source = IrrigationSource.measured
    db.commit()

    def get(metric: str) -> list[tuple[str, Decimal, str]]:
        response = _series(client, farm, headers, metric=metric, block_id=block_id, **RANGE)
        assert response.status_code == 200, response.text
        return _points(response.json())

    assert get("water_left_mm") == [
        ("2026-06-01", D("70"), "calculated"),
        ("2026-06-03", D("60"), "calculated"),
    ]
    assert get("depletion_mm") == [
        ("2026-06-01", D("30"), "calculated"),
        ("2026-06-03", D("40"), "calculated"),
    ]
    assert get("crop_water_use_mm") == [
        ("2026-06-01", D("4.2"), "calculated"),
        ("2026-06-03", D("5"), "calculated"),
    ]
    # Two 5 mm events on day 1; none on day 2 (absent, not 0); a measured one on day 3.
    assert get("applied_mm") == [
        ("2026-06-01", D("10"), "calculated"),
        ("2026-06-03", D("5"), "measured"),
    ]
    assert get("kg") == [("2026-06-02", D("150.5"), "calculated")]


def test_series_errors_and_scoping(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "series-e@agrect.app")
    other, other_headers, _ = _owner(make_user, make_farm, auth_header, "series-o@agrect.app")
    other_block = str(_ops_block(client, other, other_headers)["id"])

    def fields(response) -> dict[str, str]:  # noqa: ANN001
        assert response.status_code == 422, response.text
        return response.json()["fields"]

    assert fields(_series(client, farm, headers, metric="water_left_mm", **RANGE)) == {
        "block_id": "series.block_required"
    }
    assert fields(
        _series(client, farm, headers, metric="tmax", **{"from": "2026-01-01", "to": "2028-01-02"})
    ) == {"to": "series.range_too_long"}
    allowed = _series(
        client, farm, headers, metric="tmax", **{"from": "2027-01-01", "to": "2028-12-31"}
    )
    assert allowed.status_code == 200  # 731 days
    assert fields(
        _series(client, farm, headers, metric="tmax", **{"from": "2026-06-03", "to": "2026-06-01"})
    ) == {"to": "series.range_invalid"}
    assert fields(
        _series(client, farm, headers, metric="pest_count", block_id=other_block, **RANGE)
    ) == {"metric": "series.metric_unavailable"}
    assert fields(_series(client, farm, headers, metric="ndvi", **RANGE)) == {
        "metric": "series.metric_unknown"
    }

    foreign = _series(client, farm, headers, metric="kg", block_id=other_block, **RANGE)
    assert foreign.status_code == 404
    assert _series(client, farm, other_headers, metric="tmax", **RANGE).status_code == 404
    assert (
        client.get(f"/v1/farms/{farm.id}/series/metrics", headers=other_headers).status_code == 404
    )

    default = _series(client, farm, headers, metric="tmax")
    assert default.status_code == 200
    today = datetime.now(UTC).astimezone(ZONE).date()
    assert default.json()["date_to"] == today.isoformat()
    assert default.json()["date_from"] == (today - timedelta(days=29)).isoformat()


def test_dashboard_chart_crud_validation_and_scoping(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "charts@agrect.app")
    other, other_headers, _ = _owner(make_user, make_farm, auth_header, "charts-o@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    other_block = str(_ops_block(client, other, other_headers)["id"])
    base = f"/v1/farms/{farm.id}/dashboard-charts"

    created = client.post(
        base,
        headers=headers,
        json={
            "title": "  Water  ",
            "series": [
                {"metric": "water_left_mm", "block_id": block_id},
                {"metric": "rain", "block_id": block_id},
            ],
            "range": {"preset": "last_30d", "from": "2026-01-01", "to": "2026-01-31"},
        },
    )
    assert created.status_code == 201, created.text
    chart = created.json()
    assert created.headers["ETag"] == "1"
    assert chart["title"] == "Water"
    # A farm metric drops the block; a preset carries no dates.
    assert chart["series"] == [
        {"metric": "water_left_mm", "block_id": block_id},
        {"metric": "rain", "block_id": None},
    ]
    assert chart["range"] == {"preset": "last_30d", "from": None, "to": None}
    assert chart["position"] == 0
    assert chart["version"] == 1

    second = client.post(
        base,
        headers=headers,
        json={
            "title": "Heat",
            "series": [{"metric": "tmax"}],
            "range": {"preset": "custom", "from": "2026-06-01", "to": "2026-06-30"},
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["position"] == 1
    assert second.json()["range"] == {"preset": "custom", "from": "2026-06-01", "to": "2026-06-30"}

    listed = client.get(base, headers=headers)
    assert listed.status_code == 200
    assert [row["title"] for row in listed.json()["charts"]] == ["Water", "Heat"]

    # Validation codes.
    def post_fields(body: dict[str, object]) -> dict[str, str]:
        response = client.post(base, headers=headers, json=body)
        assert response.status_code == 422, response.text
        return response.json()["fields"]

    seven = {"preset": "last_7d"}
    assert post_fields({"title": "x", "series": [], "range": seven}) == {
        "series": "dashboard.series_count"
    }
    assert post_fields({"title": "x", "series": [{"metric": "tmax"}] * 3, "range": seven}) == {
        "series": "dashboard.series_count"
    }
    assert post_fields({"title": "x", "series": [{"metric": "ndvi"}], "range": seven}) == {
        "series": "dashboard.metric_unknown"
    }
    assert post_fields({"title": "x", "series": [{"metric": "kg"}], "range": seven}) == {
        "series": "dashboard.block_required"
    }
    assert post_fields({"title": " ", "series": [{"metric": "tmax"}], "range": seven}) == {
        "title": "dashboard.title_required"
    }
    assert post_fields(
        {
            "title": "x",
            "series": [{"metric": "tmax"}],
            "range": {"preset": "custom", "from": "2026-06-01"},
        }
    ) == {"range": "dashboard.range_dates_required"}
    foreign_block = client.post(
        base,
        headers=headers,
        json={"title": "x", "series": [{"metric": "kg", "block_id": other_block}], "range": seven},
    )
    assert foreign_block.status_code == 404

    # Update with If-Match; a stale version is refused.
    path = f"{base}/{chart['id']}"
    patched = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"title": "Water left", "range": {"preset": "season"}, "position": 5},
    )
    assert patched.status_code == 200, patched.text
    assert patched.headers["ETag"] == "2"
    assert patched.json()["title"] == "Water left"
    assert patched.json()["range"]["preset"] == "season"
    assert patched.json()["position"] == 5
    assert patched.json()["series"] == chart["series"]
    stale = client.patch(path, headers={**headers, "If-Match": "1"}, json={"title": "Old"})
    assert stale.status_code == 409
    assert stale.json()["code"] == "conflict.version"
    assert client.patch(path, headers=headers, json={"title": "No match"}).status_code == 428
    bad_patch = client.patch(path, headers={**headers, "If-Match": "2"}, json={"series": []})
    assert bad_patch.status_code == 422
    assert bad_patch.json()["fields"] == {"series": "dashboard.series_count"}

    # Scoping: another owner cannot reach the farm; the chart id is not found on another farm.
    assert client.get(base, headers=other_headers).status_code == 404
    elsewhere = client.patch(
        f"/v1/farms/{other.id}/dashboard-charts/{chart['id']}",
        headers={**other_headers, "If-Match": "2"},
        json={"title": "Mine"},
    )
    assert elsewhere.status_code == 404
    assert elsewhere.json()["code"] == "dashboard.chart_not_found"

    # Delete with If-Match.
    assert client.delete(path, headers={**headers, "If-Match": "1"}).status_code == 409
    assert client.delete(path, headers={**headers, "If-Match": "2"}).status_code == 204
    assert client.delete(path, headers={**headers, "If-Match": "2"}).status_code == 404
    assert [row["title"] for row in client.get(base, headers=headers).json()["charts"]] == ["Heat"]
