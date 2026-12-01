"""Grower alert rules through the API and evaluate_farm (D-100)."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.alerts.models import Alert, AlertState
from app.modules.alerts.rules import TEMPLATES
from app.modules.alerts.service import evaluate_farm
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.weather.models import FarmThresholds, WeatherHourly
from tests.test_operations_api import _ops_block, _owner
from tests.test_week_review_api import _crop_setting, _weather

ZONE = ZoneInfo("Africa/Algiers")
H = timedelta(hours=1)
# Whole hour now: rule saves evaluate at the real time, which is in the same hour.
NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

Owner = tuple[Farm, dict[str, str], AppUser]


@pytest.fixture
def owner(
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> Owner:
    return _owner(make_user, make_farm, auth_header, "rules-owner@agrect.app")


@pytest.fixture
def stranger(
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> Owner:
    return _owner(make_user, make_farm, auth_header, "rules-stranger@agrect.app")


def _rule(**fields: object) -> dict[str, object]:
    body: dict[str, object] = {
        "name": "Frost",
        "parameter": "air_temp",
        "condition": "below",
        "threshold": "0",
        "horizon": "24",
    }
    body.update(fields)
    return body


def _create(client: TestClient, farm: Farm, headers: dict[str, str], **fields: object):
    return client.post(f"/v1/farms/{farm.id}/alert-rules", headers=headers, json=_rule(**fields))


def _hour(db: Session, farm: Farm, ts: datetime, **values: str) -> None:
    db.add(
        WeatherHourly(
            farm_id=farm.id,
            ts=ts,
            is_forecast=ts > NOW,
            issued_at=NOW,
            **{key: Decimal(value) for key, value in values.items()},
        )
    )


def _temps(db: Session, farm: Farm, start: datetime, temps: list[str]) -> None:
    for index, temp in enumerate(temps):
        _hour(db, farm, start + index * H, temp_c=temp)
    db.commit()


def _evaluate(db: Session, farm: Farm, at: datetime) -> None:
    evaluate_farm(db, db.get(Farm, farm.id), at)  # type: ignore[arg-type]
    db.commit()


def _rule_alerts(db: Session, farm: Farm) -> list[Alert]:
    db.expire_all()
    return list(
        db.scalars(
            select(Alert)
            .where(Alert.farm_id == farm.id, Alert.kind == "rule")
            .order_by(Alert.first_seen, Alert.id)
        ).all()
    )


def _live(db: Session, farm: Farm) -> list[Alert]:
    return [row for row in _rule_alerts(db, farm) if row.state != AlertState.resolved]


# --- parameters and templates --------------------------------------------------------


def test_parameters_and_templates_ship_no_threshold(client: TestClient, owner: Owner) -> None:
    farm, headers, _user = owner
    listed = client.get(f"/v1/farms/{farm.id}/alert-rules/parameters", headers=headers)
    assert listed.status_code == 200, listed.text
    parameters = {row["code"]: row for row in listed.json()}
    assert set(parameters) == {
        "air_temp",
        "heat_hours",
        "vpd",
        "wind_speed",
        "wind_gust",
        "rain_forecast",
        "gdd_total",
        "chill_total",
        "leaf_wetness",
        "station_status",
    }
    assert [code for code, row in parameters.items() if not row["available"]] == [
        "leaf_wetness",
        "station_status",
    ]
    assert parameters["air_temp"] == {
        "code": "air_temp",
        "unit": "degc",
        "scope": "farm",
        "horizons": ["now", "6", "12", "24", "48", "72"],
        "available": True,
    }
    assert parameters["rain_forecast"]["horizons"] == ["6", "12", "24", "48", "72"]
    assert parameters["gdd_total"]["scope"] == "block"
    assert parameters["gdd_total"]["horizons"] == ["now"]
    assert parameters["chill_total"]["scope"] == "farm"

    templates = client.get(f"/v1/farms/{farm.id}/alert-rules/templates", headers=headers).json()
    assert [row["code"] for row in templates] == [
        "frost_risk",
        "heat",
        "high_vpd",
        "strong_wind",
        "rain_coming",
        "wet_leaves",
        "gdd_target",
        "chill_target",
        "station_offline",
    ]
    for row in templates:
        assert set(row) == {"code", "parameter", "condition", "horizon", "available"}
        assert row["horizon"] in parameters[row["parameter"]]["horizons"]
    # No default number anywhere: not in the API, not in the code.
    assert all(not hasattr(template, "threshold") for template in TEMPLATES)
    assert {row["code"] for row in templates if not row["available"]} == {
        "wet_leaves",
        "station_offline",
    }


# --- CRUD ------------------------------------------------------------------------------


def test_rule_field_errors(client: TestClient, owner: Owner, stranger: Owner) -> None:
    farm, headers, _user = owner

    def fields(**changes: object) -> dict[str, str]:
        response = _create(client, farm, headers, **changes)
        assert response.status_code == 422, response.text
        return response.json()["fields"]

    assert fields(name="  ") == {"name": "alert_rule.name_required"}
    assert fields(name="x" * 201) == {"name": "alert_rule.name_too_long"}
    assert fields(parameter="soil_temp") == {"parameter": "alert_rule.parameter_unknown"}
    assert fields(parameter="leaf_wetness", horizon="now") == {
        "parameter": "alert_rule.parameter_unavailable"
    }
    assert fields(threshold=None) == {"threshold": "alert_rule.threshold_required"}
    assert fields(condition="between", threshold="2") == {
        "threshold_high": "alert_rule.threshold_required"
    }
    for high in ("2", "1"):
        assert fields(condition="between", threshold="2", threshold_high=high) == {
            "threshold_high": "alert_rule.threshold_order"
        }
    assert fields(parameter="gdd_total", condition="reaches", horizon="24") == {
        "horizon": "alert_rule.horizon_not_allowed"
    }
    assert fields(parameter="rain_forecast", horizon="now") == {
        "horizon": "alert_rule.horizon_not_allowed"
    }
    assert fields(parameter="rain_forecast", lasting_h=2) == {
        "lasting_h": "alert_rule.lasting_not_allowed"
    }
    assert fields(blocks="chosen") == {"block_ids": "alert_rule.blocks_required"}
    other_farm, other_headers, other_user = stranger
    assert fields(notify_user_ids=[str(other_user.id)]) == {
        "notify_user_ids": "alert_rule.user_unknown"
    }
    their_block = str(_ops_block(client, other_farm, other_headers, name="Theirs")["id"])
    foreign = _create(client, farm, headers, blocks="chosen", block_ids=[their_block])
    assert foreign.status_code == 404
    assert foreign.json()["code"] == "block.not_found"
    assert client.get(f"/v1/farms/{farm.id}/alert-rules", headers=headers).json()["rules"] == []


def test_rule_crud_with_if_match(client: TestClient, owner: Owner, stranger: Owner) -> None:
    farm, headers, user = owner
    created = _create(client, farm, headers, horizon=24, lasting_h=2)
    assert created.status_code == 201, created.text
    assert created.headers["ETag"] == "1"
    rule = created.json()
    assert rule["horizon"] == "24"
    assert rule["unit"] == "degc"
    assert rule["notify_user_ids"] == [str(user.id)]
    assert rule["channels"] == ["app"]
    assert (rule["blocks"], rule["block_ids"]) == ("all", [])
    assert (rule["repeat"], rule["enabled"], rule["threshold_high"]) == (
        "once_per_event",
        True,
        None,
    )
    url = f"/v1/farms/{farm.id}/alert-rules/{rule['id']}"

    change = {"condition": "between", "threshold": "-2", "threshold_high": "1"}
    assert client.patch(url, headers=headers, json=change).status_code == 428
    assert client.patch(url, headers={**headers, "If-Match": "9"}, json=change).status_code == 409
    saved = client.patch(url, headers={**headers, "If-Match": "1"}, json=change)
    assert saved.status_code == 200, saved.text
    assert saved.headers["ETag"] == "2"
    assert (saved.json()["threshold"], saved.json()["threshold_high"]) == ("-2", "1")
    assert saved.json()["lasting_h"] == 2

    block_id = str(_ops_block(client, farm, headers)["id"])
    second = client.patch(
        url,
        headers={**headers, "If-Match": "2"},
        json={
            "condition": "below",
            "blocks": "chosen",
            "block_ids": [block_id, block_id],
            "channels": ["app", "sms"],
            "repeat": "hourly_while_active",
            "enabled": False,
        },
    ).json()
    assert second["threshold_high"] is None  # only kept for "between"
    assert second["block_ids"] == [block_id]
    assert second["channels"] == ["app", "sms"]
    assert (second["repeat"], second["enabled"], second["version"]) == (
        "hourly_while_active",
        False,
        3,
    )
    bad = client.patch(url, headers={**headers, "If-Match": "3"}, json={"parameter": "chill_total"})
    assert bad.json()["fields"] == {"horizon": "alert_rule.horizon_not_allowed"}

    listed = client.get(f"/v1/farms/{farm.id}/alert-rules", headers=headers).json()["rules"]
    assert [row["id"] for row in listed] == [rule["id"]]

    other_farm, other_headers, _other = stranger
    hidden = f"/v1/farms/{other_farm.id}/alert-rules/{rule['id']}"
    assert client.patch(
        hidden, headers={**other_headers, "If-Match": "3"}, json={}
    ).status_code == (404)
    assert client.delete(hidden, headers={**other_headers, "If-Match": "3"}).status_code == 404
    assert client.get(f"/v1/farms/{farm.id}/alert-rules", headers=other_headers).status_code == 404

    assert client.delete(url, headers=headers).status_code == 428
    assert client.delete(url, headers={**headers, "If-Match": "3"}).status_code == 204
    assert client.get(f"/v1/farms/{farm.id}/alert-rules", headers=headers).json()["rules"] == []


# --- evaluation --------------------------------------------------------------------------


def test_once_per_event_dedupes_until_the_condition_clears(
    client: TestClient, db: Session, owner: Owner
) -> None:
    farm, headers, _user = owner
    rule = _create(client, farm, headers).json()
    _temps(db, farm, NOW + 2 * H, ["-1", "-3", "-2"])
    _evaluate(db, farm, NOW)

    [alert] = _rule_alerts(db, farm)
    assert alert.severity.value == "warning"
    assert alert.message_code == "alert.rule_fired"
    assert alert.block_id is None
    assert alert.dedupe_key == f"rule:{rule['id']}:farm:{(NOW + 2 * H).isoformat()}"
    assert alert.params == {
        "rule_id": rule["id"],
        "rule_name": "Frost",
        "parameter": "air_temp",
        "value": "-3",
        "unit": "degc",
        "at": (NOW + 2 * H).isoformat(),
    }
    first = (alert.id, alert.last_seen, alert.version, dict(alert.params))

    # An hour later the event goes on: same alert, not touched (never re-fires).
    _evaluate(db, farm, NOW + H)
    [again] = _rule_alerts(db, farm)
    assert (again.id, again.last_seen, again.version, again.params) == first
    # Acknowledged is still the same event.
    acknowledged = client.post(
        f"/v1/farms/{farm.id}/alerts/{again.id}/acknowledge",
        headers={**headers, "If-Match": str(again.version)},
    )
    assert acknowledged.status_code == 200, acknowledged.text
    _evaluate(db, farm, NOW + H)
    assert [(row.id, row.state) for row in _rule_alerts(db, farm)] == [
        (again.id, AlertState.acknowledged)
    ]

    # The condition clears: resolved.
    db.execute(delete(WeatherHourly).where(WeatherHourly.farm_id == farm.id))
    _temps(db, farm, NOW + 2 * H, ["4", "5", "6"])
    _evaluate(db, farm, NOW + H)
    assert [row.state for row in _rule_alerts(db, farm)] == [AlertState.resolved]

    # A new event: a new alert.
    db.execute(delete(WeatherHourly).where(WeatherHourly.farm_id == farm.id))
    _temps(db, farm, NOW + 5 * H, ["-4"])
    _evaluate(db, farm, NOW + H)
    rows = _rule_alerts(db, farm)
    assert [row.state for row in rows] == [AlertState.resolved, AlertState.open]
    assert rows[1].id != again.id
    assert rows[1].params["value"] == "-4"


def test_hourly_while_active_refreshes_last_seen(
    client: TestClient, db: Session, owner: Owner
) -> None:
    farm, headers, _user = owner
    _create(client, farm, headers, repeat="hourly_while_active")
    _temps(db, farm, NOW + 2 * H, ["-1", "-3", "-2"])
    _evaluate(db, farm, NOW)
    [alert] = _live(db, farm)
    key, first_version = alert.dedupe_key, alert.version
    assert alert.last_seen == NOW

    _evaluate(db, farm, NOW + H)
    [again] = _live(db, farm)
    assert (again.id, again.dedupe_key) == (alert.id, key)
    assert again.last_seen == NOW + H
    # The cold run now starts in the past for a forecast window: the key stays the event's.
    _evaluate(db, farm, NOW + 2 * H + timedelta(minutes=30))
    [third] = _live(db, farm)
    assert (third.id, third.dedupe_key) == (alert.id, key)
    assert third.params["at"] == (NOW + 3 * H).isoformat()
    assert third.version > first_version  # params changed: content version moves


def test_now_horizon_lasting_and_wind(client: TestClient, db: Session, owner: Owner) -> None:
    farm, headers, _user = owner
    vpd = _create(
        client,
        farm,
        headers,
        name="Dry air",
        parameter="vpd",
        condition="above",
        threshold="2",
        horizon="now",
        lasting_h=2,
    ).json()
    gust = _create(
        client,
        farm,
        headers,
        name="Gusts",
        parameter="wind_gust",
        condition="reaches",
        threshold="15",
        horizon="6",
    ).json()
    _create(
        client,
        farm,
        headers,
        name="Spray wind",
        parameter="wind_speed",
        condition="between",
        threshold="5",
        threshold_high="8",
        horizon="12",
        lasting_h=3,
    )
    _hour(db, farm, NOW - H, vpd_kpa="2.4", wind_ms="1", gust_ms="3")
    _hour(db, farm, NOW, vpd_kpa="2.6", wind_ms="1", gust_ms="3")
    _hour(db, farm, NOW + H, vpd_kpa="1", wind_ms="6", gust_ms="9")
    _hour(db, farm, NOW + 2 * H, vpd_kpa="1", wind_ms="7", gust_ms="15")
    _hour(db, farm, NOW + 3 * H, vpd_kpa="1", wind_ms="3", gust_ms="9")
    _hour(db, farm, NOW + 4 * H, vpd_kpa="1", wind_ms="6", gust_ms="9")
    db.commit()
    _evaluate(db, farm, NOW)

    fired = {row.params["rule_id"]: row for row in _live(db, farm)}
    assert set(fired) == {vpd["id"], gust["id"]}  # wind speed: only 2 hours in a row
    assert fired[vpd["id"]].params["value"] == "2.6"
    assert fired[vpd["id"]].params["at"] == (NOW - H).isoformat()
    assert fired[gust["id"]].params["value"] == "15"
    assert fired[gust["id"]].params["unit"] == "m_s"


def test_heat_hours_and_rain_forecast(client: TestClient, db: Session, owner: Owner) -> None:
    farm, headers, _user = owner
    heat = _create(
        client,
        farm,
        headers,
        name="Heat hours",
        parameter="heat_hours",
        condition="reaches",
        threshold="3",
        horizon="24",
    ).json()
    rain = _create(
        client,
        farm,
        headers,
        name="Rain",
        parameter="rain_forecast",
        condition="above",
        threshold="5",
        horizon="12",
    ).json()
    for index, (temp, mm) in enumerate([("36", "2"), ("35", "2"), ("37", "2"), ("30", "0")]):
        _hour(db, farm, NOW + (index + 1) * H, temp_c=temp, rain_mm=mm)
    _hour(db, farm, NOW + 13 * H, temp_c="20", rain_mm="9")  # beyond 12 h
    db.commit()

    _evaluate(db, farm, NOW)
    # No heat threshold set: heat hours have no value, so only rain fires (2 + 2 + 2 = 6 mm).
    fired = {row.params["rule_id"]: row for row in _live(db, farm)}
    assert set(fired) == {rain["id"]}
    assert (fired[rain["id"]].params["value"], fired[rain["id"]].params["unit"]) == ("6", "mm")

    db.add(FarmThresholds(farm_id=farm.id, heat_c=Decimal("35")))
    db.commit()
    _evaluate(db, farm, NOW)
    fired = {row.params["rule_id"]: row for row in _live(db, farm)}
    assert set(fired) == {rain["id"], heat["id"]}
    assert (fired[heat["id"]].params["value"], fired[heat["id"]].params["unit"]) == ("3", "h")


def test_gdd_total_per_block_and_chill_total(client: TestClient, db: Session, owner: Owner) -> None:
    farm, headers, _user = owner
    today = NOW.astimezone(ZONE).date()
    yesterday = today - timedelta(days=1)
    north = str(_ops_block(client, farm, headers, name="North")["id"])
    south = str(_ops_block(client, farm, headers, name="South")["id"])
    chosen = _create(
        client,
        farm,
        headers,
        name="GDD 10",
        parameter="gdd_total",
        condition="reaches",
        threshold="10",
        horizon="now",
        blocks="chosen",
        block_ids=[north],
    ).json()
    every = _create(
        client,
        farm,
        headers,
        name="GDD 8",
        parameter="gdd_total",
        condition="reaches",
        threshold="8",
        horizon="now",
    ).json()
    _create(
        client,
        farm,
        headers,
        name="GDD 11",
        parameter="gdd_total",
        condition="reaches",
        threshold="11",
        horizon="now",
    )
    chill = _create(
        client,
        farm,
        headers,
        name="Chill",
        parameter="chill_total",
        condition="reaches",
        threshold="1",
        horizon="now",
    ).json()
    _crop_setting(db, farm, yesterday)
    # (5 + 25) / 2 − 10 = 5 degree days and 0.5 chill portions per day.
    _weather(db, farm, yesterday, tmax="25", rain="0", frost=0)
    _weather(db, farm, today, tmax="25", rain="0", frost=0)
    _weather(db, farm, today + timedelta(days=1), tmax="25", rain="0", frost=0)  # forecast
    db.add(FarmThresholds(farm_id=farm.id, chill_season_start=yesterday))
    db.commit()

    _evaluate(db, farm, NOW)
    fired = sorted(
        (row.params["rule_id"], None if row.block_id is None else str(row.block_id))
        for row in _live(db, farm)
    )
    assert fired == sorted(
        [
            (chosen["id"], north),
            (every["id"], north),
            (every["id"], south),
            (chill["id"], None),
        ]
    )
    values = {(row.params["rule_id"], row.params["value"]) for row in _live(db, farm)}
    assert (chosen["id"], "10") in values
    assert (chill["id"], "1.0") in values


def test_disabled_rule_does_not_fire_and_deleted_rule_resolves(
    client: TestClient, db: Session, owner: Owner
) -> None:
    farm, headers, _user = owner
    off = _create(client, farm, headers, name="Off", enabled=False).json()
    on = _create(client, farm, headers, name="On").json()
    _temps(db, farm, NOW + 2 * H, ["-1"])
    _evaluate(db, farm, NOW)
    assert [row.params["rule_id"] for row in _live(db, farm)] == [on["id"]]
    assert off["id"] not in {row.params["rule_id"] for row in _rule_alerts(db, farm)}

    deleted = client.delete(
        f"/v1/farms/{farm.id}/alert-rules/{on['id']}", headers={**headers, "If-Match": "1"}
    )
    assert deleted.status_code == 204
    # Deleting schedules an evaluation: the rule's live alert is resolved.
    assert [row.state for row in _rule_alerts(db, farm)] == [AlertState.resolved]


def test_fired_lists_rule_alerts_only(
    client: TestClient, db: Session, owner: Owner, stranger: Owner
) -> None:
    farm, headers, _user = owner
    _create(client, farm, headers)
    _temps(db, farm, NOW + 2 * H, ["-1"])
    _evaluate(db, farm, NOW)
    url = f"/v1/farms/{farm.id}/alert-rules/fired"

    fired = client.get(url, headers=headers)
    assert fired.status_code == 200, fired.text
    rows = fired.json()["alerts"]
    assert [row["kind"] for row in rows] == ["rule"]
    assert rows[0]["message_code"] == "alert.rule_fired"
    everything = client.get(f"/v1/farms/{farm.id}/alerts", headers=headers).json()["alerts"]
    assert len(everything) >= len(rows)

    today = NOW.astimezone(ZONE).date()
    later = (today + timedelta(days=2)).isoformat()
    empty = client.get(url, headers=headers, params={"from": later, "to": later})
    assert empty.json()["alerts"] == []
    bad = client.get(
        url, headers=headers, params={"from": today.isoformat(), "to": date(2020, 1, 1).isoformat()}
    )
    assert bad.status_code == 422
    assert bad.json()["fields"] == {"to": "alert_rule.range_invalid"}
    other_farm, other_headers, _other = stranger
    assert client.get(url, headers=other_headers).status_code == 404
    theirs = client.get(f"/v1/farms/{other_farm.id}/alert-rules/fired", headers=other_headers)
    assert theirs.json()["alerts"] == []
