"""Week review: per-block and farm sections, previous-week change, errors, fixed query count."""

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.alerts.models import Alert, AlertSeverity, AlertState
from app.modules.auth.models import AppUser
from app.modules.catalog.loader import load_catalog
from app.modules.catalog.models import Crop, StageDef
from app.modules.farms.models import Farm
from app.modules.phenology.models import PredictionLabel, StagePrediction
from app.modules.soilwater.models import WaterBalanceDaily, WbStatus
from app.modules.weather.models import FarmThresholds, GddMethod, GddSetting, WeatherDaily
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import (
    _count_queries,
    _harvest,
    _irrigate,
    _observe,
    _season,
    _stage_codes,
)
from tests.vectors import D

ZONE = ZoneInfo("Africa/Algiers")


def _weeks() -> tuple[date, date]:
    """Sunday of the last complete farm-local week (the default) and of the week before."""
    today = datetime.now(UTC).astimezone(ZONE).date()
    current = today - timedelta(days=(today.weekday() + 1) % 7) - timedelta(days=7)
    return current, current - timedelta(days=7)


def _value(metric: dict[str, object]) -> Decimal | None:
    value = metric["value"]
    return None if value is None else D(str(value))


def _weather(db: Session, farm: Farm, day: date, *, tmax: str, rain: str, frost: int) -> None:
    db.add(
        WeatherDaily(
            farm_id=farm.id,
            date=day,
            tmin_c=Decimal("5"),
            tmax_c=Decimal(tmax),
            tmean_c=None,
            rain_mm=Decimal(rain),
            frost_h=frost,
            heat_h=2,
            chill_h=3,
            chill_portions=Decimal("0.5"),
            hours_count=24,
            is_forecast=False,
            source="estimated",
            inputs_hash="0" * 64,
        )
    )


def _balance(
    db: Session, farm: Farm, block_id: str, day: date, *, etc: str, depletion: str, soon: bool
) -> None:
    db.add(
        WaterBalanceDaily(
            block_id=block_id,
            date=day,
            farm_id=farm.id,
            etc_mm=Decimal(etc),
            rain_mm=Decimal("1"),
            depletion_mm=Decimal(depletion),
            taw_mm=Decimal("100"),
            raw_mm=Decimal("50"),
            status=WbStatus.irrigate_soon if soon else WbStatus.ok,
            is_forecast=False,
            inputs_hash="0" * 64,
        )
    )


def _alert(
    db: Session,
    farm: Farm,
    kind: str,
    first_seen: datetime,
    resolved_at: datetime | None,
    block_id: str | None = None,
) -> None:
    db.add(
        Alert(
            farm_id=farm.id,
            block_id=block_id,
            kind=kind,
            severity=AlertSeverity.warning,
            state=AlertState.open if resolved_at is None else AlertState.resolved,
            dedupe_key=f"{kind}:test",
            message_code=f"alert.{kind}",
            params={},
            first_seen=first_seen,
            last_seen=first_seen,
            resolved_at=resolved_at,
        )
    )


def _at(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=ZONE).astimezone(UTC)


def _crop_setting(db: Session, farm: Farm, start: date) -> None:
    load_catalog()
    crop_id = db.scalar(select(Crop.id).where(Crop.code == "table_grape"))
    db.add(
        GddSetting(
            farm_id=farm.id,
            crop_id=crop_id,
            base_c=Decimal("10"),
            upper_c=None,
            method=GddMethod.average,
            start_date=start,
        )
    )


def _spray(
    client: TestClient,
    farm: Farm,
    headers: dict[str, str],
    block_id: str,
    product_id: str,
    machine_id: str,
    on: date,
) -> None:
    saved = client.post(
        f"/v1/farms/{farm.id}/operations",
        headers=headers,
        json={
            "block_id": block_id,
            "type": "crop_protection_spray",
            "date": on.isoformat(),
            "start_at": _at(on, 20).isoformat(),
            "duration_min": 60,
            "products": [
                {"product_id": product_id, "rate": "2", "rate_unit": "l", "rate_basis": "per_block"}
            ],
            "labour": {"headcount": 3, "hours_each": "4"},
            "machines": [{"machine_id": machine_id, "hours": "2", "fuel_l": "10"}],
        },
    )
    assert saved.status_code == 201, saved.text


def _product_and_machine(
    client: TestClient, farm: Farm, headers: dict[str, str], price_from: date
) -> tuple[str, str]:
    product = client.post(
        f"/v1/farms/{farm.id}/products",
        headers=headers,
        json={
            "name": "Copper",
            "kind": "crop_protection",
            "unit": "l",
            "preharvest_interval_days": 30,
            "reentry_h": 48,
        },
    )
    assert product.status_code == 201, product.text
    price = client.post(
        f"/v1/farms/{farm.id}/prices",
        headers=headers,
        json={
            "resource": "product",
            "product_id": product.json()["id"],
            "valid_from": price_from.isoformat(),
            "dzd_per_unit": "100",
        },
    )
    assert price.status_code == 201, price.text
    machine = client.post(
        f"/v1/farms/{farm.id}/machines",
        headers=headers,
        json={"type": "tractor", "name": "T1"},
    )
    assert machine.status_code == 201, machine.text
    return str(product.json()["id"]), str(machine.json()["id"])


def test_week_review_two_blocks(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "week@agrect.app")
    week, previous = _weeks()
    north = str(_ops_block(client, farm, headers, name="North")["id"])
    south = str(_ops_block(client, farm, headers, name="South")["id"])
    product_id, machine_id = _product_and_machine(client, farm, headers, previous)
    # North: a spray on the Sunday evening (re-entry 48 h and PHI 30 days still running).
    _spray(client, farm, headers, north, product_id, machine_id, week + timedelta(days=6))
    # South: one pruning the week before.
    pruned = client.post(
        f"/v1/farms/{farm.id}/operations",
        headers=headers,
        json={"block_id": south, "type": "pruning", "date": previous.isoformat()},
    )
    assert pruned.status_code == 201, pruned.text

    # Seeded rows (after the saves, so no handler rewrites them).
    db.add(FarmThresholds(farm_id=farm.id, chill_season_start=previous))
    _crop_setting(db, farm, previous)
    for offset in range(7):
        _weather(db, farm, week + timedelta(days=offset), tmax="25", rain="1", frost=1)
        _weather(db, farm, previous + timedelta(days=offset), tmax="23", rain="2", frost=0)
        _balance(
            db,
            farm,
            north,
            week + timedelta(days=offset),
            etc="4",
            depletion="30",
            soon=offset in (1, 2),
        )
        _balance(
            db,
            farm,
            north,
            previous + timedelta(days=offset),
            etc="3",
            depletion="20",
            soon=False,
        )
    valve = _valve_ids(db, north)[0]
    _irrigate(db, farm, user, north, valve, week + timedelta(days=1))
    _irrigate(db, farm, user, north, valve, week + timedelta(days=3))
    _irrigate(db, farm, user, north, valve, previous + timedelta(days=2))
    codes = _stage_codes(db)
    season = _season(db, farm, north, previous)
    observed = _observe(db, farm, user, season, codes[0], week + timedelta(days=2))
    crop_id = db.scalar(select(Crop.id).where(Crop.code == "table_grape"))
    upcoming = db.scalar(
        select(StageDef).where(StageDef.crop_id == crop_id, StageDef.code == codes[1])
    )
    assert upcoming is not None
    db.add(
        StagePrediction(
            block_season_id=season.id,
            stage_def_id=upcoming.id,
            farm_id=farm.id,
            label=PredictionLabel.predicted,
            predicted_on=week + timedelta(days=20),
            run_at=datetime.now(UTC),
            inputs_hash="0" * 64,
        )
    )
    _harvest(db, farm, user, south, week + timedelta(days=4), 1, "300")
    _alert(
        db,
        farm,
        "heat_forecast",
        _at(previous + timedelta(days=1), 10),
        _at(week + timedelta(days=4), 10),
    )
    _alert(
        db,
        farm,
        "irrigate_soon",
        _at(week + timedelta(days=1), 10),
        _at(week + timedelta(days=3), 10),
        block_id=north,
    )
    _alert(db, farm, "frost_forecast", _at(week + timedelta(days=5), 10), None)
    db.commit()

    response = client.get(f"/v1/farms/{farm.id}/week-review", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["week_start"] == week.isoformat()
    assert body["week_end"] == (week + timedelta(days=6)).isoformat()
    rows = {row["block"]["name"]: row for row in body["blocks"]}
    assert list(rows) == ["North", "South"]
    n, s = rows["North"], rows["South"]

    # Water.
    water = n["water"]
    assert _value(water["irrigation_mm"]) == D("10")
    assert water["irrigation_mm"]["source"] == "calculated"
    assert _value(water["irrigation_m3"]) == D("20")
    assert _value(water["crop_water_use_mm"]) == D("28")
    assert _value(water["rain_mm"]) == D("7")
    assert _value(water["water_left_mm"]) == D("70")
    assert _value(water["water_left_pct_taw"]) == D("70")
    assert _value(water["irrigate_soon_days"]) == D("2")
    assert _value(s["water"]["irrigation_mm"]) == D("0")
    assert s["water"]["crop_water_use_mm"] == {"value": None, "unit": "mm", "source": None}
    assert s["water"]["water_left_mm"]["value"] is None

    # Climate: (25 + 5) / 2 − 10 = 5 degree days a day.
    climate = n["climate"]
    assert _value(climate["degree_days"]["gained"]) == D("35")
    assert climate["degree_days"]["method"] == "average"
    assert D(climate["degree_days"]["base_c"]) == D("10")
    assert _value(climate["chill"]["portions"]) == D("3.5")
    assert climate["chill"]["portions_status"] in ("calculated_unverified", "calculated")
    assert _value(climate["chill"]["hours"]) == D("21")
    assert _value(climate["frost_h"]) == D("7")
    assert _value(climate["heat_h"]) == D("14")
    assert _value(climate["tmin_c"]) == D("5")
    assert _value(climate["tmax_c"]) == D("25")
    assert climate["tmax_c"]["source"] == "estimated"

    # Stages.
    assert n["stages"]["confirmed"] == [
        {
            "code": observed.code,
            "names": {"fr": observed.name_fr, "ar": observed.name_ar, "en": observed.name_en},
            "date": (week + timedelta(days=2)).isoformat(),
            "source": "entered",
        }
    ]
    assert n["stages"]["next_predicted"]["code"] == codes[1]
    assert n["stages"]["next_predicted"]["date"] == (week + timedelta(days=20)).isoformat()
    assert n["stages"]["next_predicted"]["source"] == "calculated"
    assert s["stages"] == {"confirmed": [], "next_predicted": None}

    # Operations, work and cost.
    ops = n["operations"]
    assert _value(ops["count"]) == D("1")
    assert ops["by_type"] == [{"type": "crop_protection_spray", "count": 1}]
    assert [(p["name"], D(p["total"]), p["unit"]) for p in ops["products"]] == [
        ("Copper", D("2"), "l")
    ]
    assert sorted(item["kind"] for item in ops["safety_active"]) == ["phi", "reentry"]
    phi = next(item for item in ops["safety_active"] if item["kind"] == "phi")
    assert phi["clear_on"] == (week + timedelta(days=36)).isoformat()
    assert phi["product"] == "Copper"
    assert _value(n["work"]["labour_h"]) == D("12")
    assert _value(n["work"]["machine_h"]) == D("2")
    assert _value(n["work"]["fuel_l"]) == D("10")
    assert _value(n["cost"]["total_dzd"]) == D("200")
    assert D(n["cost"]["by_category"]["product"]) == D("200")
    assert n["cost"]["missing_prices"] == [
        "resource.labour_h",
        "resource.machine_h",
        "resource.fuel_l",
    ]
    assert n["cost"]["unit_mismatches"] == []

    # Harvest.
    assert _value(s["harvest"]["kg"]) == D("300")
    assert _value(s["harvest"]["kg_ha"]) == D("200")
    assert _value(n["harvest"]["kg"]) == D("0")
    assert n["harvest"]["kg_ha"]["value"] is None

    # Alerts: block rows carry their own alerts; the farm counts every alert.
    assert n["alerts"]["raised_by_kind"] == {"irrigate_soon": 1}
    assert n["alerts"]["resolved_by_kind"] == {"irrigate_soon": 1}
    assert n["alerts"]["open_at_end_by_kind"] == {}
    farm_alerts = body["farm"]["alerts"]
    assert farm_alerts["raised_by_kind"] == {"frost_forecast": 1, "irrigate_soon": 1}
    assert farm_alerts["resolved_by_kind"] == {"heat_forecast": 1, "irrigate_soon": 1}
    assert farm_alerts["open_at_end_by_kind"] == {"frost_forecast": 1}
    assert _value(farm_alerts["open_at_end"]) == D("1")

    # Farm totals.
    totals = body["farm"]
    assert _value(totals["water"]["irrigation_m3"]) == D("20")
    assert _value(totals["water"]["rain_mm"]) == D("7")
    assert _value(totals["harvest"]["kg"]) == D("300")
    assert _value(totals["harvest"]["kg_ha"]) == D("200")
    assert _value(totals["operations"]["count"]) == D("1")
    assert _value(totals["work"]["labour_h"]) == D("12")
    assert _value(totals["cost"]["total_dzd"]) == D("200")

    # The week before, and the change calculated on the server.
    before = body["previous_week"]
    assert before["week_start"] == previous.isoformat()
    prev_rows = {row["block"]["name"]: row for row in before["blocks"]}
    assert _value(prev_rows["North"]["water"]["irrigation_mm"]) == D("5")
    assert _value(prev_rows["North"]["climate"]["degree_days"]["gained"]) == D("28")
    assert prev_rows["North"]["operations"]["safety_active"] == []
    assert before["farm"]["operations"]["by_type"] == [{"type": "pruning", "count": 1}]
    assert before["farm"]["alerts"]["raised_by_kind"] == {"heat_forecast": 1}
    assert before["farm"]["alerts"]["open_at_end_by_kind"] == {"heat_forecast": 1}

    change = {row["block_id"]: row["values"] for row in body["change"]["blocks"]}
    assert D(change[north]["water.irrigation_mm"]) == D("5")
    assert D(change[north]["climate.degree_days.gained"]) == D("7")
    assert D(change[north]["water.crop_water_use_mm"]) == D("7")
    assert change[south]["water.crop_water_use_mm"] is None
    assert D(change[south]["harvest.kg"]) == D("300")
    farm_change = body["change"]["farm"]
    assert D(farm_change["water.irrigation_m3"]) == D("10")
    assert D(farm_change["climate.frost_h"]) == D("7")
    assert D(farm_change["water.rain_mm"]) == D("-7")
    assert D(farm_change["operations.count"]) == D("0")
    assert D(farm_change["alerts.raised"]) == D("1")


def test_week_review_empty_week_not_sunday_and_scoping(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "week-empty@agrect.app")
    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "week-other@agrect.app")
    _ops_block(client, farm, headers)

    empty = client.get(
        f"/v1/farms/{farm.id}/week-review",
        headers=headers,
        params={"week_start": "2026-05-31"},
    )
    assert empty.status_code == 200, empty.text
    body = empty.json()
    assert body["week_start"] == "2026-05-31"
    assert body["week_end"] == "2026-06-06"
    assert body["previous_week"]["week_start"] == "2026-05-24"
    block = body["blocks"][0]
    # Counted from records: zero.
    for section, field in (
        ("water", "irrigation_mm"),
        ("operations", "count"),
        ("harvest", "kg"),
        ("work", "labour_h"),
        ("work", "machine_h"),
        ("cost", "total_dzd"),
        ("alerts", "raised"),
    ):
        assert _value(block[section][field]) == D("0"), (section, field)
    # Measured or calculated from stored days: null.
    for section, field in (
        ("water", "crop_water_use_mm"),
        ("water", "rain_mm"),
        ("water", "water_left_mm"),
        ("water", "irrigate_soon_days"),
        ("climate", "frost_h"),
        ("climate", "tmin_c"),
        ("climate", "tmax_c"),
        ("harvest", "kg_ha"),
    ):
        assert block[section][field]["value"] is None, (section, field)
        assert block[section][field]["source"] is None, (section, field)
    assert block["climate"]["degree_days"]["gained"]["value"] is None
    assert block["climate"]["chill"]["portions"]["value"] is None
    assert block["stages"] == {"confirmed": [], "next_predicted": None}
    assert block["operations"]["products"] == []
    assert block["cost"]["missing_prices"] == []
    assert body["farm"]["water"]["rain_mm"]["value"] is None
    assert D(body["change"]["farm"]["operations.count"]) == D("0")
    assert body["change"]["farm"]["water.rain_mm"] is None

    not_sunday = client.get(
        f"/v1/farms/{farm.id}/week-review",
        headers=headers,
        params={"week_start": "2026-06-01"},  # a Monday
    )
    assert not_sunday.status_code == 422
    assert not_sunday.json()["fields"] == {"week_start": "week_review.not_sunday"}

    hidden = client.get(f"/v1/farms/{farm.id}/week-review", headers=other_headers)
    assert hidden.status_code == 404


def test_week_review_query_count_does_not_grow_with_blocks(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "week-q@agrect.app")
    week, previous = _weeks()
    product_id, machine_id = _product_and_machine(client, farm, headers, previous)
    _crop_setting(db, farm, previous)
    for offset in range(14):
        _weather(db, farm, previous + timedelta(days=offset), tmax="25", rain="1", frost=0)
    db.commit()

    def measure() -> int:
        with _count_queries() as seen:
            response = client.get(f"/v1/farms/{farm.id}/week-review", headers=headers)
        assert response.status_code == 200, response.text
        return len(seen)

    def add_block(name: str) -> None:
        block_id = str(_ops_block(client, farm, headers, name=name)["id"])
        _spray(client, farm, headers, block_id, product_id, machine_id, week + timedelta(days=1))
        _balance(db, farm, block_id, week + timedelta(days=6), etc="4", depletion="10", soon=True)
        _irrigate(db, farm, user, block_id, _valve_ids(db, block_id)[0], week + timedelta(days=2))
        season = _season(db, farm, block_id, previous)
        _observe(db, farm, user, season, _stage_codes(db)[0], week + timedelta(days=3))
        _harvest(db, farm, user, block_id, week + timedelta(days=4), 1, "10")
        db.commit()

    add_block("A")
    one = measure()
    add_block("B")
    add_block("C")
    three = measure()
    assert one == three


def test_week_review_chill_uses_the_season_of_the_week_reviewed(
    client: TestClient,
    db: Session,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "week-chill@agrect.app")
    _ops_block(client, farm, headers)
    db.add(FarmThresholds(farm_id=farm.id, chill_season_start=date(2000, 11, 1)))
    # A January week of the 2025-26 season, whatever today's season is.
    for offset in range(14):
        _weather(
            db, farm, date(2025, 12, 28) + timedelta(days=offset), tmax="12", rain="0", frost=0
        )
    # Week of Sun 26 Oct 2025: the 2025-26 season starts on its Saturday (1 Nov).
    # Week of Sun 29 Oct 2023: rows Sunday to Tuesday only, before that season's start (Wed 1 Nov).
    for offset in range(7):
        _weather(
            db, farm, date(2025, 10, 26) + timedelta(days=offset), tmax="20", rain="0", frost=0
        )
    for offset in range(3):
        _weather(
            db, farm, date(2023, 10, 29) + timedelta(days=offset), tmax="20", rain="0", frost=0
        )
    db.commit()

    def chill(week_start: str) -> tuple[dict[str, object], dict[str, object], str | None]:
        response = client.get(
            f"/v1/farms/{farm.id}/week-review",
            headers=headers,
            params={"week_start": week_start},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["blocks"][0]["climate"]["chill"] == body["farm"]["climate"]["chill"]
        return (
            body["farm"]["climate"]["chill"]["portions"],
            body["previous_week"]["farm"]["climate"]["chill"]["portions"],
            body["change"]["farm"]["climate.chill.portions"],
        )

    current, previous, change = chill("2026-01-04")
    assert _value(current) == D("3.5")
    assert current["source"] == "calculated"
    assert _value(previous) == D("3.5")
    assert change is not None and D(change) == D("0")

    # Only the Saturday counts; the week before has no rows.
    current, previous, _ = chill("2025-10-26")
    assert _value(current) == D("0.5")
    assert previous == {"value": None, "unit": "portions", "source": None}

    # 29-31 Oct 2023 fall before that week's season start (1 Nov 2023): null, not 0.
    current, _, _ = chill("2023-10-29")
    assert current == {"value": None, "unit": "portions", "source": None}
