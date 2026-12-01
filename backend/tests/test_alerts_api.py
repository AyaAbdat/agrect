"""Alerts engine through the database and API: dedupe, resolve, acknowledge, settings, scoping."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import runner
from app.jobs.models import JobRun, JobStatus
from app.modules.alerts.models import Alert, AlertState
from app.modules.alerts.service import evaluate_farm
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.soilwater.models import WaterBalanceDaily, WbStatus
from app.modules.weather.client import HourlyObservation, WeatherProviderError
from app.modules.weather.models import FarmThresholds
from tests.test_operations_api import _ops_block, _owner

ZONE = ZoneInfo("Africa/Algiers")


def _obs(ts: datetime, temp: str) -> HourlyObservation:
    return HourlyObservation(
        ts=ts,
        temp_c=Decimal(temp),
        rh_pct=Decimal("60"),
        rain_mm=Decimal("0"),
        rain_prob_pct=None,
        wind_ms=Decimal("1"),
        gust_ms=Decimal("2"),
        wind_dir_deg=Decimal("90"),
        rad_wm2=Decimal("0"),
        et0_mm=Decimal("0.1"),
    )


def _forecast(monkeypatch: pytest.MonkeyPatch, temps: list[str], *, fail: bool = False) -> None:
    """Mocked Open-Meteo: one hour per value, starting 2 h from now."""
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
    rows = [_obs(start + timedelta(hours=index), temp) for index, temp in enumerate(temps)]

    def feed(_lat: Decimal, _lon: Decimal) -> list[HourlyObservation]:
        if fail:
            raise WeatherProviderError("down")
        return rows

    monkeypatch.setattr("app.modules.weather.service.fetch_forecast", feed)


def _alerts(db: Session, farm: Farm, kind: str | None = None) -> list[Alert]:
    db.expire_all()
    stmt = select(Alert).where(Alert.farm_id == farm.id).order_by(Alert.first_seen)
    if kind is not None:
        stmt = stmt.where(Alert.kind == kind)
    return list(db.scalars(stmt).all())


def _evaluate(db: Session, farm: Farm) -> None:
    evaluate_farm(db, db.get(Farm, farm.id))  # type: ignore[arg-type]
    db.commit()


def test_frost_dedupe_acknowledge_resolve_and_count(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-frost@agrect.app")
    _forecast(monkeypatch, ["3", "-1", "-2.5", "1"])
    assert runner.service_refresh() == {farm.id: JobStatus.ok}

    frost = _alerts(db, farm, "frost_forecast")
    assert len(frost) == 1
    assert frost[0].state == AlertState.open
    assert frost[0].params["min_temp_c"] == "-2.5"
    assert _alerts(db, farm, "weather_stale") == []
    first_seen, version = frost[0].first_seen, frost[0].version

    # Evaluating again changes nothing but last_seen (dedupe; ETag stays valid).
    _evaluate(db, farm)
    again = _alerts(db, farm, "frost_forecast")
    assert len(again) == 1
    assert again[0].first_seen == first_seen
    assert again[0].version == version
    assert again[0].last_seen > first_seen

    count = client.get(f"/v1/farms/{farm.id}/alerts/count", headers=headers).json()
    assert count == {"critical": 1, "warning": 0, "info": 0, "total": 1}
    listed = client.get(f"/v1/farms/{farm.id}/alerts", headers=headers).json()["alerts"]
    assert [row["kind"] for row in listed] == ["frost_forecast"]
    assert listed[0]["message_code"] == "alert.frost_forecast"
    assert listed[0]["source"] == "calculated"

    alert_id = frost[0].id
    no_match = client.post(f"/v1/farms/{farm.id}/alerts/{alert_id}/acknowledge", headers=headers)
    assert no_match.status_code == 428
    acked = client.post(
        f"/v1/farms/{farm.id}/alerts/{alert_id}/acknowledge",
        headers={**headers, "If-Match": str(version)},
    )
    assert acked.status_code == 200, acked.text
    assert acked.json()["state"] == "acknowledged"
    assert acked.json()["acknowledged_by"] is not None
    assert acked.headers["ETag"] == str(version + 1)
    stale = client.post(
        f"/v1/farms/{farm.id}/alerts/{alert_id}/acknowledge",
        headers={**headers, "If-Match": str(version)},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "conflict.version"
    count = client.get(f"/v1/farms/{farm.id}/alerts/count", headers=headers).json()
    assert count["total"] == 0

    # The cold passes: the acknowledged alert is resolved automatically.
    _forecast(monkeypatch, ["3", "4", "5"])
    runner.service_refresh()
    resolved = _alerts(db, farm, "frost_forecast")
    assert [row.state for row in resolved] == [AlertState.resolved]
    assert resolved[0].resolved_at is not None
    history = client.get(
        f"/v1/farms/{farm.id}/alerts", headers=headers, params={"state": "resolved"}
    ).json()["alerts"]
    assert [row["kind"] for row in history] == ["frost_forecast"]
    assert client.get(f"/v1/farms/{farm.id}/alerts", headers=headers).json()["alerts"] == []

    # Frost again: a new alert (the resolved one stays history).
    _forecast(monkeypatch, ["-1"])
    runner.service_refresh()
    rows = _alerts(db, farm, "frost_forecast")
    assert [row.state for row in rows] == [AlertState.resolved, AlertState.open]


def test_weather_stale_raised_when_refresh_fails(
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = make_user("alerts-stale@agrect.app", "password-alerts")
    farm = make_farm(user, "Stale farm", Decimal("36.5"), Decimal("3.2"))
    _forecast(monkeypatch, ["10"], fail=True)
    assert runner.service_refresh() == {farm.id: JobStatus.error}
    stale = _alerts(db, farm, "weather_stale")
    assert len(stale) == 1
    assert stale[0].params["last_refresh"] is None

    _forecast(monkeypatch, ["10"])
    assert runner.service_refresh() == {farm.id: JobStatus.ok}
    assert [row.state for row in _alerts(db, farm, "weather_stale")] == [AlertState.resolved]


def test_failed_evaluation_never_masks_the_refresh_error(
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user = make_user("alerts-mask@agrect.app", "password-alerts")
    farm = make_farm(user, "Mask farm", Decimal("36.5"), Decimal("3.2"))
    _forecast(monkeypatch, ["10"], fail=True)

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("evaluation broke")

    monkeypatch.setattr(runner, "evaluate_farm", broken)
    # Alembic's fileConfig (run by the test database setup) disables existing loggers.
    monkeypatch.setattr(runner.logger, "disabled", False)
    with caplog.at_level(logging.ERROR, logger="app.jobs.runner"):
        assert runner.service_refresh() == {farm.id: JobStatus.error}
    run = db.scalars(select(JobRun).where(JobRun.farm_id == farm.id)).one()
    assert run.message is not None
    assert run.message.startswith("WeatherProviderError")
    messages = [record.getMessage() for record in caplog.records]
    refresh_at = next(i for i, m in enumerate(messages) if m.startswith("weather refresh failed"))
    evaluation_at = next(i for i, m in enumerate(messages) if m.startswith("alert evaluation"))
    assert refresh_at < evaluation_at


def test_heat_needs_setting_and_settings_api(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-heat@agrect.app")
    _forecast(monkeypatch, ["30", "41", "36"])
    runner.service_refresh()
    assert _alerts(db, farm, "heat_forecast") == []

    settings = client.get(f"/v1/farms/{farm.id}/alert-settings", headers=headers)
    assert settings.status_code == 200
    assert settings.json() == {
        "frost_threshold_c": None,
        "frost_threshold_effective_c": "0",
        "frost_threshold_source": "definition",
        "heat_threshold_c": None,
        "weather_stale_hours": 6,
        "version": 0,
    }
    assert settings.headers["ETag"] == "0"

    missing = client.put(
        f"/v1/farms/{farm.id}/alert-settings", headers=headers, json={"weather_stale_hours": 6}
    )
    assert missing.status_code == 428
    saved = client.put(
        f"/v1/farms/{farm.id}/alert-settings",
        headers={**headers, "If-Match": "0"},
        json={"frost_threshold_c": "1.5", "heat_threshold_c": "40", "weather_stale_hours": 12},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["frost_threshold_source"] == "entered"
    assert body["frost_threshold_effective_c"] == "1.5"
    assert body["heat_threshold_c"] == "40"
    assert body["weather_stale_hours"] == 12
    assert body["version"] == 1
    # One frost value in the app: the farm thresholds used by weather (D-047).
    db.expire_all()
    thresholds = db.get(FarmThresholds, farm.id)
    assert thresholds is not None
    assert thresholds.frost_c == Decimal("1.5")
    assert thresholds.heat_c == Decimal("40")

    heat = _alerts(db, farm, "heat_forecast")
    assert len(heat) == 1
    assert heat[0].params["max_temp_c"] == "41"

    stale = client.put(
        f"/v1/farms/{farm.id}/alert-settings",
        headers={**headers, "If-Match": "0"},
        json={"weather_stale_hours": 6},
    )
    assert stale.status_code == 409
    out_of_range = client.put(
        f"/v1/farms/{farm.id}/alert-settings",
        headers={**headers, "If-Match": "1"},
        json={"weather_stale_hours": 0},
    )
    assert out_of_range.status_code == 422

    # Heat back off (null): the alert resolves.
    off = client.put(
        f"/v1/farms/{farm.id}/alert-settings",
        headers={**headers, "If-Match": "1"},
        json={"heat_threshold_c": None, "weather_stale_hours": 12},
    )
    assert off.status_code == 200, off.text
    assert off.json()["heat_threshold_c"] is None
    assert off.json()["frost_threshold_c"] == "1.5"
    assert [row.state for row in _alerts(db, farm, "heat_forecast")] == [AlertState.resolved]


def test_low_stock_from_min_stock_and_stock_moves(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-stock@agrect.app")
    product = client.post(
        f"/v1/farms/{farm.id}/products",
        headers=headers,
        json={"name": "Copper", "kind": "crop_protection", "unit": "l"},
    ).json()
    assert product["min_stock"] is None
    patched = client.patch(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(product["version"])},
        json={"min_stock": "5"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["min_stock"] == "5"
    bad = client.patch(
        f"/v1/products/{product['id']}",
        headers={**headers, "If-Match": str(patched.json()["version"])},
        json={"min_stock": "-1"},
    )
    assert bad.status_code == 422

    bought = client.post(
        f"/v1/farms/{farm.id}/stock-moves",
        headers=headers,
        json={"product_id": product["id"], "date": "2026-03-01", "qty": "3", "kind": "purchase"},
    )
    assert bought.status_code == 201, bought.text
    low = _alerts(db, farm, "low_stock")
    assert len(low) == 1
    assert low[0].params == {"product": "Copper", "unit": "l", "on_hand": "3", "min_stock": "5"}
    stock = client.get(f"/v1/farms/{farm.id}/stock", headers=headers).json()["items"]
    assert stock[0]["low"] is True

    # Buying up to the level (not below it) resolves the alert.
    more = client.post(
        f"/v1/farms/{farm.id}/stock-moves",
        headers=headers,
        json={"product_id": product["id"], "date": "2026-03-02", "qty": "2", "kind": "purchase"},
    )
    assert more.status_code == 201
    assert [row.state for row in _alerts(db, farm, "low_stock")] == [AlertState.resolved]
    stock = client.get(f"/v1/farms/{farm.id}/stock", headers=headers).json()["items"]
    assert stock[0]["low"] is False

    # Deleting the purchase (a stock move) brings it back.
    removed = client.delete(f"/v1/stock-moves/{more.json()['id']}", headers=headers)
    assert removed.status_code == 204
    assert [row.state for row in _alerts(db, farm, "low_stock")] == [
        AlertState.resolved,
        AlertState.open,
    ]


def test_low_stock_unit_mismatch_gives_no_alert(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-mismatch@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    product = client.post(
        f"/v1/farms/{farm.id}/products",
        headers=headers,
        json={"name": "Litre product", "kind": "crop_protection", "unit": "l", "min_stock": "5"},
    ).json()
    # A line in kg against a litre product: on hand is not known, so no low-stock alert.
    used = client.post(
        f"/v1/farms/{farm.id}/operations",
        headers=headers,
        json={
            "block_id": block_id,
            "type": "crop_protection_spray",
            "date": "2026-03-01",
            "products": [
                {
                    "product_id": product["id"],
                    "rate": "1",
                    "rate_unit": "kg",
                    "rate_basis": "per_block",
                }
            ],
        },
    )
    assert used.status_code == 201, used.text
    assert used.json()["warnings"] == [{"code": "inputs.unit_mismatch", "product": "Litre product"}]
    # Created with min_stock and no stock, the alert opened at once (D-092); the unit
    # mismatch then makes on hand unknown, so it is resolved and none is live.
    assert [row.state for row in _alerts(db, farm, "low_stock")] == [AlertState.resolved]
    stock = client.get(f"/v1/farms/{farm.id}/stock", headers=headers).json()["items"]
    assert stock[0]["low"] is None


def test_reentry_and_phi_from_operation_save(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-safety@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    product = client.post(
        f"/v1/farms/{farm.id}/products",
        headers=headers,
        json={
            "name": "Fungicide",
            "kind": "crop_protection",
            "unit": "l",
            "preharvest_interval_days": 7,
            "reentry_h": 24,
        },
    ).json()
    now = datetime.now(UTC).replace(microsecond=0)
    today = now.astimezone(ZONE).date()
    saved = client.post(
        f"/v1/farms/{farm.id}/operations",
        headers=headers,
        json={
            "block_id": block_id,
            "type": "crop_protection_spray",
            "date": today.isoformat(),
            "start_at": (now - timedelta(hours=1)).isoformat(),
            "duration_min": 30,
            "products": [
                {
                    "product_id": product["id"],
                    "rate": "1",
                    "rate_unit": "l",
                    "rate_basis": "per_block",
                }
            ],
        },
    )
    assert saved.status_code == 201, saved.text
    op = saved.json()

    reentry = _alerts(db, farm, "reentry_active")
    phi = _alerts(db, farm, "phi_active")
    assert len(reentry) == 1 and len(phi) == 1
    assert str(reentry[0].block_id) == block_id
    assert reentry[0].params["product"] == "Fungicide"
    expected_end = now - timedelta(hours=1) + timedelta(minutes=30) + timedelta(hours=24)
    assert datetime.fromisoformat(reentry[0].params["end"]) == expected_end
    assert phi[0].params == {
        "end_date": (today + timedelta(days=7)).isoformat(),
        "product": "Fungicide",
    }
    by_block = client.get(
        f"/v1/farms/{farm.id}/alerts", headers=headers, params={"block_id": block_id}
    ).json()["alerts"]
    assert {row["kind"] for row in by_block} >= {"reentry_active", "phi_active"}

    # Deleting the operation removes the condition: both resolve.
    removed = client.delete(
        f"/v1/operations/{op['id']}", headers={**headers, "If-Match": str(op["version"])}
    )
    assert removed.status_code == 204
    assert [row.state for row in _alerts(db, farm, "reentry_active")] == [AlertState.resolved]
    assert [row.state for row in _alerts(db, farm, "phi_active")] == [AlertState.resolved]


def test_irrigate_soon_and_maintenance_due(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "alerts-misc@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    today = datetime.now(ZONE).date()
    db.add(
        WaterBalanceDaily(
            block_id=block_id,
            date=today,
            farm_id=farm.id,
            depletion_mm=Decimal("45"),
            taw_mm=Decimal("100"),
            raw_mm=Decimal("40"),
            status=WbStatus.irrigate_soon,
            is_forecast=False,
            inputs_hash="0" * 64,
        )
    )
    db.commit()
    machine = client.post(
        f"/v1/farms/{farm.id}/machines", headers=headers, json={"type": "tractor", "name": "T1"}
    ).json()
    client.post(
        f"/v1/machines/{machine['id']}/maintenance",
        headers=headers,
        json={
            "task": "Filters",
            "interval_days": 30,
            "last_done_date": (today - timedelta(days=40)).isoformat(),
        },
    )
    _evaluate(db, farm)
    irrigate = _alerts(db, farm, "irrigate_soon")
    assert len(irrigate) == 1
    assert str(irrigate[0].block_id) == block_id
    assert irrigate[0].params["depletion_mm"] == "45"
    maintenance = _alerts(db, farm, "maintenance_due")
    assert len(maintenance) == 1
    assert maintenance[0].message_code == "alert.maintenance_overdue"
    assert maintenance[0].params["task"] == "Filters"
    assert maintenance[0].params["machine"] == "T1"

    row = db.get(WaterBalanceDaily, (block_id, today))
    assert row is not None
    row.status = WbStatus.ok
    db.commit()
    _evaluate(db, farm)
    assert [r.state for r in _alerts(db, farm, "irrigate_soon")] == [AlertState.resolved]


def test_alerts_scoping_404(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm_a, headers_a, _ = _owner(make_user, make_farm, auth_header, "alerts-a@agrect.app")
    farm_b, headers_b, _ = _owner(make_user, make_farm, auth_header, "alerts-b@agrect.app")
    _evaluate(db, farm_a)  # never refreshed, has a location -> weather_stale
    alert = _alerts(db, farm_a, "weather_stale")[0]
    base = f"/v1/farms/{farm_a.id}"
    assert client.get(f"{base}/alerts", headers=headers_b).status_code == 404
    assert client.get(f"{base}/alerts/count", headers=headers_b).status_code == 404
    assert client.get(f"{base}/alert-settings", headers=headers_b).status_code == 404
    assert (
        client.put(
            f"{base}/alert-settings",
            headers={**headers_b, "If-Match": "0"},
            json={"weather_stale_hours": 6},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{base}/alerts/{alert.id}/acknowledge", headers={**headers_b, "If-Match": "1"}
        ).status_code
        == 404
    )
    # Farm B's own path with farm A's alert id: not found either.
    assert (
        client.post(
            f"/v1/farms/{farm_b.id}/alerts/{alert.id}/acknowledge",
            headers={**headers_b, "If-Match": "1"},
        ).status_code
        == 404
    )
    assert client.get(f"{base}/alerts", headers=headers_a).status_code == 200
