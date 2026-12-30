"""Pivot costs (D-132): a fixture season checked by hand, prices, switches, access, compare."""

from __future__ import annotations

import runpy
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.access import route_rule
from app.modules.catalog.loader import load_catalog
from app.modules.pivots import calc
from app.modules.pivots.models import PivotLog
from app.modules.registry.models import Block, BlockStatus
from tests.test_access_api import OWN, _invite, _join, _setup
from tests.test_cost_settings_api import (
    _machine,
    _patch,
    _post,
    _running,
    _switches,
    _wage,
    _worker,
)
from tests.test_pivot_logs_api import _irrigation, _product, _ready_pivot

SEASON = {"season": 2026}


def D(value: object) -> Decimal:
    return Decimal(str(value))


def _price(client: TestClient, farm, headers, amount: str, since: str, **what: object) -> dict:
    body = {"valid_from": since, "dzd_per_unit": amount, **what}
    return _post(client, headers, f"/v1/farms/{farm.id}/prices", body)


def _pivot(client: TestClient, farm, owner, name: str, genset: dict | None, net: str = "40") -> str:
    """A ready pivot block growing wheat (the fixture farm sets wheat's season to calendar
    years, D-142)."""
    settings = {} if genset is None else {"genset_machine_id": genset["id"]}
    block = _ready_pivot(client, farm, owner, name, **settings)
    load_catalog()
    crops = client.get("/v1/catalog/crops", headers=owner).json()
    wheat = next(row["id"] for row in crops if row["code"] == "wheat")
    _patch(
        client,
        owner,
        f"/v1/blocks/{block['id']}",
        block["version"],
        {"net_area_ha": net, "crop_id": wheat},
    )
    return block["id"]


def _log(client: TestClient, owner, block: str, day: str, hours: str, **extra: object) -> dict:
    body = _irrigation(date=day, hours=hours, **extra)
    return _post(client, owner, f"/v1/blocks/{block}/pivot/logs", body)


def _refuel(client: TestClient, owner, genset: dict, day: str, litres: str) -> None:
    body = {"kind": "refuel", "date": day, "fuel_l": litres}
    _post(client, owner, f"/v1/machines/{genset['id']}/upkeep", body)


def _costs(client: TestClient, headers, block: str, **params: object) -> dict:
    response = client.get(
        f"/v1/blocks/{block}/pivot/costs", headers=headers, params=params or SEASON
    )
    assert response.status_code == 200, response.text
    return response.json()


def _compare(client: TestClient, headers, farm, **params: object) -> dict:
    response = client.get(
        f"/v1/farms/{farm.id}/pivots/compare", headers=headers, params=params or SEASON
    )
    assert response.status_code == 200, response.text
    return response.json()


def _farm(farm) -> str:
    return f"/v1/farms/{farm.id}"


def _page(client: TestClient, headers, base: str, season: int = 2026) -> dict:
    """The farm or block Costs page."""
    response = client.get(f"{base}/costs", headers=headers, params={"season": season})
    assert response.status_code == 200, response.text
    return response.json()


def _sources(row: dict) -> dict[str, Decimal]:
    return {source: D(dzd) for source, dzd in row["by_source"].items()}


def _amounts(body: dict) -> dict[str, Decimal]:
    return {source: D(dzd) for source, dzd in body["totals_dzd"].items()}


@pytest.fixture
def season(client: TestClient, make_user, make_farm, auth_header: OWN) -> dict:
    """One pivot (40 ha net) with a season of known records; the amounts are in the test."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    tractor = _machine(client, farm, owner, "Tractor")
    ali = _worker(client, farm, owner, "Ali")
    block = _pivot(client, farm, owner, "Pivot 1", genset)
    # Wheat on this farm runs on calendar years, a season start the farmer can set (D-142).
    crop = client.get(f"/v1/blocks/{block}", headers=owner).json()["crop"]["id"]
    starts = client.put(
        f"/v1/farms/{farm.id}/season-starts",
        headers=owner,
        json={"crops": [{"crop_id": crop, "month": 1, "day": 1}]},
    )
    assert starts.status_code == 200, starts.text
    urea = _product(client, farm, owner, name="Urea", kind="fertiliser", unit="kg")
    seed = _product(client, farm, owner, name="Seed", kind="seed", unit="kg")
    fungicide = _product(client, farm, owner, name="Fungicide", kind="crop_protection", unit="l")
    _price(client, farm, owner, "100", "2026-01-01", resource="product", product_id=urea)
    _price(client, farm, owner, "120", "2026-06-01", resource="product", product_id=urea)
    _price(client, farm, owner, "80", "2026-01-01", resource="product", product_id=seed)
    _price(client, farm, owner, "2000", "2026-01-01", resource="product", product_id=fungicide)
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    _price(client, farm, owner, "35", "2026-06-01", resource="fuel_l")
    _running(client, farm, owner, genset, "500", "2026-01-01")
    _running(client, farm, owner, tractor, "1000", "2026-01-01")
    _wage(client, farm, owner, "300", "2026-01-01", worker_id=ali["id"])

    operations = f"/v1/farms/{farm.id}/operations"
    sowing = {
        "block_id": block,
        "type": "sowing",
        "date": "2026-03-10",
        "products": [
            {"product_id": seed, "rate": "5", "rate_unit": "kg", "rate_basis": "per_ha"},
        ],
        "labour": {"worker_ids": [ali["id"]], "hours_each": "5"},
        "machines": [{"machine_id": tractor["id"], "hours": "5", "fuel_l": "40"}],
    }
    spray = {
        "block_id": block,
        "type": "crop_protection_spray",
        "date": "2026-04-05",
        "products": [
            {"product_id": fungicide, "rate": "250", "rate_unit": "ml", "rate_basis": "per_ha"},
        ],
    }
    _post(client, owner, operations, sowing)
    _post(client, owner, operations, spray)
    run = _log(client, owner, block, "2026-05-10", "24")
    fertigation = _log(
        client,
        owner,
        block,
        "2026-06-15",
        "12",
        kind="fertigation",
        products=[{"product_id": urea, "quantity": "100", "unit": "kg"}],
    )
    _refuel(client, owner, genset, "2026-05-12", "150")
    _refuel(client, owner, genset, "2026-06-16", "102")
    # Outside the season: never counted.
    _log(client, owner, block, "2025-12-31", "10")
    _refuel(client, owner, genset, "2025-12-31", "99")
    return {
        "farm": farm,
        "owner": owner,
        "block": block,
        "genset": genset,
        "tractor": tractor,
        "ali": ali,
        "urea": urea,
        "run": run,
        "fertigation": fertigation,
    }


def test_fixture_season_by_hand(client: TestClient, season: dict) -> None:
    body = _costs(client, season["owner"], season["block"])
    assert (body["period_from"], body["period_to"]) == ("2026-01-01", "2026-12-31")
    assert _amounts(body) == {
        "inputs": D(28000),  # seed 5 kg/ha x 40 ha x 80 = 16000; urea 100 kg x 120 = 12000
        "sprays": D(20000),  # 0.25 L/ha x 40 ha x 2000
        "diesel": D(8070),  # 150 L x 30 + 102 L x 35
        "genset": D(18000),  # (24 + 12) h x 500
        "labour": D(1500),  # 5 h x 300
        "equipment": D(5000),  # 5 h x 1000
        "fuel": D(1200),  # 40 L x 30
    }
    assert D(body["total_dzd"]) == 81770
    assert D(body["per_ha_dzd"]) == D("2044.25")  # 81770 / 40
    # 252 L in 36 h.
    assert D(body["run_hours"]) == 36 and D(body["diesel_l"]) == 252
    assert D(body["diesel_l_h"]) == 7
    # Running costs only: 8070 + 18000 + 1500 = 27570; no seed, fertiliser, spray or tractor.
    mm = D(season["run"]["mm_applied"]) + D(season["fertigation"]["mm_applied"])
    assert D(body["mm_applied"]) == mm and mm > 0
    assert D(body["per_mm_dzd"]) == (D(27570) / mm).quantize(D("0.01"))
    assert body["missing_prices"] == [] and body["unit_mismatches"] == []
    assert body["labour_counted"] is True and body["equipment_counted"] is True
    assert body["genset_shared"] is False and body["genset_counted"] is True
    assert body["source"] == "calculated"

    june = _costs(
        client, season["owner"], season["block"], **{"from": "2026-06-01", "to": "2026-06-30"}
    )
    assert _amounts(june) == {"inputs": D(12000), "diesel": D(3570), "genset": D(6000)}
    assert D(june["diesel_l_h"]) == D("8.5")  # 102 L / 12 h
    fert_mm = D(season["fertigation"]["mm_applied"])
    assert D(june["per_mm_dzd"]) == (D(9570) / fert_mm).quantize(D("0.01"))


def test_finished_task_on_the_pivot_counts(client: TestClient, season: dict) -> None:
    task = {
        "title": "Grease",
        "status": "done",
        "block_id": season["block"],
        "hours": "2",
        "job_date": "2026-07-01",
        "done_by_worker_id": season["ali"]["id"],
        "tractor_id": season["tractor"]["id"],
    }
    _post(client, season["owner"], f"/v1/farms/{season['farm'].id}/tasks", task)
    amounts = _amounts(_costs(client, season["owner"], season["block"]))
    assert amounts["labour"] == 2100 and amounts["equipment"] == 7000


def test_switches_leave_labour_and_equipment_out(client: TestClient, season: dict) -> None:
    owner, block, farm = season["owner"], season["block"], season["farm"]
    mm = D(_costs(client, owner, block)["mm_applied"])
    _switches(client, farm, owner, False, True)
    body = _costs(client, owner, block)
    assert "labour" not in body["totals_dzd"] and body["labour_counted"] is False
    assert D(body["total_dzd"]) == 80270
    assert D(body["per_mm_dzd"]) == (D(26070) / mm).quantize(D("0.01"))
    _switches(client, farm, owner, True, False)
    body = _costs(client, owner, block)
    assert {"genset", "equipment"}.isdisjoint(body["totals_dzd"])
    assert body["equipment_counted"] is False
    # Diesel and tractor fuel still count.
    assert D(body["total_dzd"]) == 58770
    assert D(body["per_mm_dzd"]) == (D(9570) / mm).quantize(D("0.01"))
    assert _compare(client, owner, farm)["equipment_counted"] is False


def test_missing_prices_are_listed_and_never_zero(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    block = _pivot(client, farm, owner, "Pivot 1", genset)
    humic = _product(client, farm, owner, name="Humic", kind="fertiliser", unit="g")
    products = [{"product_id": humic, "quantity": "2", "unit": "kg"}]
    _log(client, owner, block, "2026-05-10", "10", kind="fertigation", products=products)
    _refuel(client, owner, genset, "2026-05-10", "50")
    body = _costs(client, owner, block)
    assert body["totals_dzd"] == {} and D(body["total_dzd"]) == 0
    assert body["missing_prices"] == ["Humic", "resource.machine_h", "resource.fuel_l"]
    # The product is no running cost, so it does not make the per-mm figure partial.
    assert body["unpriced_count"] == 3 and body["per_mm_unpriced_count"] == 2
    row = _compare(client, owner, farm)["pivots"][0]
    assert row["unpriced_count"] == 3 and row["per_mm_unpriced_count"] == 2
    page, whole = _page(client, owner, f"/v1/blocks/{block}"), _page(client, owner, _farm(farm))
    for costs in (page, whole):
        assert costs["missing_prices"] == body["missing_prices"] and costs["unpriced_count"] == 3
    assert whole["blocks"][0]["unpriced_count"] == 3
    assert D(body["diesel_l_h"]) == 5
    assert _compare(client, owner, farm)["pivots"][0]["missing_prices"] == body["missing_prices"]

    # A price that starts after the record's day is still missing; one valid on it counts.
    price = {"resource": "product", "product_id": humic}
    _price(client, farm, owner, "9", "2026-05-11", **price)
    assert "Humic" in _costs(client, owner, block)["missing_prices"]
    _price(client, farm, owner, "3", "2026-05-10", **price)
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    # The genset's first rate fills the run that had none (as D-131).
    _running(client, farm, owner, genset, "500", "2026-01-01")
    body = _costs(client, owner, block)
    assert body["missing_prices"] == []
    assert body["unpriced_count"] == 0 and body["per_mm_unpriced_count"] == 0
    # 2 kg = 2000 g x 3; 50 L x 30; 10 h x 500.
    assert _amounts(body) == {"inputs": D(6000), "diesel": D(1500), "genset": D(5000)}


def test_past_runs_keep_their_genset_and_rate(
    client: TestClient, db: Session, season: dict
) -> None:
    owner, farm, block = season["owner"], season["farm"], season["block"]
    logs = f"/v1/blocks/{block}/pivot/logs"
    rates = client.get(f"/v1/farms/{farm.id}/machine-rates", headers=owner).json()["rates"]
    rate = next(row for row in rates if row["machine_id"] == season["genset"]["id"])
    _patch(client, owner, f"/v1/machine-rates/{rate['id']}", 1, {"dzd_per_h": "900", "reason": "x"})
    other = _machine(client, farm, owner, "Genset 2", type="other")
    pivot = client.get(f"/v1/blocks/{block}/pivot", headers=owner).json()
    linked = client.put(
        f"/v1/blocks/{block}/pivot",
        headers={**owner, "If-Match": str(pivot["version"])},
        json={"name": "North pivot", "flow_l_s": "50", "genset_machine_id": other["id"]},
    )
    assert linked.status_code == 200, linked.text
    amounts = _amounts(_costs(client, owner, block))
    assert amounts["genset"] == 18000 and amounts["diesel"] == 8070

    # More hours on the same day keep the rate; another day takes that day's rate.
    run = season["run"]
    longer = _patch(
        client, owner, f"{logs}/{run['id']}", 1, _irrigation(date="2026-05-10", hours="25")
    )
    assert _amounts(_costs(client, owner, block))["genset"] == 18500
    moved = _irrigation(date="2026-05-11", hours="25")
    _patch(client, owner, f"{logs}/{run['id']}", longer["version"], moved)
    assert _amounts(_costs(client, owner, block))["genset"] == 25 * 900 + 6000

    # 0049 gives existing logs what saving them would store.
    db.execute(update(PivotLog).values(genset_machine_id=None, genset_dzd_per_h=None))
    path = Path(__file__).parents[1] / "alembic/versions/0049_pivot_log_genset.py"
    _running(client, farm, owner, other, "700", "2026-06-01")
    db.execute(text(runpy.run_path(str(path))["_BACKFILL"]))
    stored = db.execute(
        select(PivotLog.genset_machine_id, PivotLog.genset_dzd_per_h).order_by(PivotLog.date)
    ).all()
    assert [str(row[0]) for row in stored] == [other["id"]] * 3
    assert [row[1] for row in stored] == [None, None, 700]
    db.rollback()


def test_shared_genset_diesel_is_counted_once(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    first = _pivot(client, farm, owner, "Pivot 1", genset)
    second = _pivot(client, farm, owner, "Pivot 2", genset)
    alone = _pivot(client, farm, owner, "Pivot 3", None)
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    _refuel(client, owner, genset, "2026-05-01", "200")

    # Refuelled but no run yet: nothing says which pivot used it.
    body = _costs(client, owner, first)
    assert body["genset_shared"] is True and body["genset_counted"] is False
    assert body["diesel_l"] is None and "diesel" not in body["totals_dzd"]

    _log(client, owner, first, "2026-05-02", "30")
    _log(client, owner, second, "2026-05-02", "10")
    _log(client, owner, alone, "2026-05-02", "10")
    rows = {row["block_name"]: row for row in _compare(client, owner, farm)["pivots"]}
    assert list(rows) == ["Pivot 1", "Pivot 2", "Pivot 3"]
    assert _amounts(rows["Pivot 1"])["diesel"] == 4500  # 30 of 40 h
    assert _amounts(rows["Pivot 2"])["diesel"] == 1500
    assert D(rows["Pivot 1"]["diesel_l_h"]) == D(rows["Pivot 2"]["diesel_l_h"]) == 5
    assert rows["Pivot 3"]["totals_dzd"] == {} and rows["Pivot 3"]["diesel_l_h"] is None
    assert rows["Pivot 3"]["genset_shared"] is False
    single = _costs(client, owner, first)
    assert {key: single[key] for key in rows["Pivot 1"] if key in single} == {
        key: value for key, value in rows["Pivot 1"].items() if key != "block_name"
    }


def test_unknown_figures_are_not_enough_data(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    block = _ready_pivot(client, farm, owner, genset_machine_id=genset["id"])["id"]
    path = f"/v1/blocks/{block}/pivot"
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    empty = _costs(client, owner, block)
    assert empty["totals_dzd"] == {} and D(empty["total_dzd"]) == 0
    for key in ("per_ha_dzd", "per_mm_dzd", "mm_applied", "run_hours", "diesel_l", "diesel_l_h"):
        assert empty[key] is None, key

    # Circles without a calibration: hours and mm of one run are unknown, so are the ratios.
    _refuel(client, owner, genset, "2026-05-01", "100")
    _log(client, owner, block, "2026-05-01", "10")
    known = _costs(client, owner, block)
    assert D(known["diesel_l_h"]) == 10 and known["per_mm_dzd"] is not None
    assert known["per_ha_dzd"] is None  # no net area
    version = client.get(f"{path}/calibration", headers=owner).json()["version"]
    cleared = client.put(
        f"{path}/calibration", headers={**owner, "If-Match": str(version)}, json={"rows": []}
    )
    assert cleared.status_code == 200, cleared.text
    circles = _irrigation(date="2026-05-02", hours=None, circles="1")
    _post(client, owner, f"{path}/logs", circles)
    unknown = _costs(client, owner, block)
    for key in ("per_mm_dzd", "mm_applied", "run_hours", "diesel_l_h"):
        assert unknown[key] is None, key
    assert _amounts(unknown)["diesel"] == 3000


def test_period_rules(client: TestClient, season: dict) -> None:
    def refused(**params: object) -> dict:
        path = f"/v1/blocks/{season['block']}/pivot/costs"
        response = client.get(path, headers=season["owner"], params=params)
        assert response.status_code == 422, response.text
        return response.json().get("fields", {})

    assert refused(**{"from": "2026-01-01"}) == {"to": "pivot_costs.date_required"}
    assert refused(to="2026-01-01") == {"from": "pivot_costs.date_required"}
    both = {"from": "2026-02-01", "to": "2026-01-01"}
    assert refused(**both) == {"to": "pivot_costs.to_before_from"}
    good = {"from": "2026-01-01", "to": "2026-02-01", "season": 2026}
    assert refused(**good) == {"season": "pivot_costs.season_or_dates"}
    refused(season=0)


def test_amounts_follow_the_money_switches(client: TestClient, season: dict) -> None:
    owner, farm, block = season["owner"], season["farm"], season["block"]

    def member(email: str, money: list[str]) -> dict[str, str]:
        parts = ["pivots_gensets"]
        return _join(client, _invite(client, farm, owner, email=email, parts=parts, money=money))

    none = member("none@example.com", [])
    fuel = member("fuel@example.com", ["fuel_genset"])
    for headers, visible in ((none, set()), (fuel, {"diesel", "genset", "equipment", "fuel"})):
        for body in (
            _costs(client, headers, block),
            _compare(client, headers, farm)["pivots"][0],
        ):
            shown = {key for key, value in body["totals_dzd"].items() if value is not None}
            assert shown == visible and len(body["totals_dzd"]) == 7
            assert body["total_dzd"] is None and body["per_ha_dzd"] is None
            assert body["per_mm_dzd"] is None and body["money_hidden"] is True
            assert D(body["diesel_l_h"]) == 7  # litres are not money


def test_access_scope_and_chosen_blocks(
    client: TestClient, season: dict, make_user, make_farm, auth_header: OWN
) -> None:
    owner, farm, block = season["owner"], season["farm"], season["block"]
    second = _pivot(client, farm, owner, "Pivot 2", season["genset"])
    _log(client, owner, second, "2026-05-10", "36")
    paths = (f"/v1/blocks/{block}/pivot/costs", f"/v1/farms/{farm.id}/pivots/compare")
    assert route_rule("/v1/blocks/{block_id}/pivot/costs") == ("pivots_gensets", None)
    assert route_rule("/v1/farms/{farm_id}/pivots/compare") == ("pivots_gensets", None)

    mapper = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    other_owner = make_user("stranger@agrect.app", "stranger-password")
    make_farm(other_owner, "Other farm", "36.1", "3.1")
    stranger = auth_header(other_owner)
    for path in paths:
        assert client.get(path, headers=mapper).status_code == 403
        assert client.get(path, headers=stranger).status_code == 404

    chosen = _join(
        client,
        _invite(
            client,
            farm,
            owner,
            email="chosen@example.com",
            parts=["pivots_gensets"],
            all_blocks=False,
            block_ids=[block],
            money=["fuel_genset"],
        ),
    )
    rows = _compare(client, chosen, farm)["pivots"]
    assert [row["block_id"] for row in rows] == [block]
    # The hidden pivot still takes its part of the shared genset: 36 of 72 h.
    assert D(rows[0]["totals_dzd"]["diesel"]) == 4035
    assert client.get(f"/v1/blocks/{second}/pivot/costs", headers=chosen).status_code == 404


def test_block_without_pivot_settings(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _post(client, owner, f"/v1/farms/{farm.id}/blocks", {"name": "Drip"})["id"]
    response = client.get(f"/v1/blocks/{block}/pivot/costs", headers=owner)
    assert response.status_code == 404 and response.json()["code"] == "pivot.not_set"
    assert _compare(client, owner, farm)["pivots"] == []


def test_cost_calcs() -> None:
    totals = {"inputs": D(900), "sprays": D(80), "diesel": D(10), "genset": D(20), "labour": D(5)}
    assert calc.running_cost({**totals, "equipment": D(7), "fuel": D(3), "water": D(2)}) == 35
    assert calc.running_cost({}) == 0
    assert calc.cost_per_mm(D(35), D(10)) == D("3.5")
    assert calc.diesel_l_h(D(252), D(36)) == 7
    assert calc.genset_share(D(30), D(40)) == D("0.75")
    for call in (
        lambda: calc.cost_per_mm(D(35), D(0)),
        lambda: calc.cost_per_mm(D(-1), D(1)),
        lambda: calc.diesel_l_h(D(1), D(0)),
        lambda: calc.genset_share(D(5), D(4)),
    ):
        with pytest.raises(calc.CalcInputError):
            call()


def test_two_pivots_running_at_the_same_time_are_charged_once(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    first = _pivot(client, farm, owner, "Pivot 1", genset)
    second = _pivot(client, farm, owner, "Pivot 2", genset)
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    _running(client, farm, owner, genset, "500", "2026-01-01")
    _refuel(client, owner, genset, "2026-05-10", "100")
    # 06:00-18:00 and 06:00-12:00: the genset ran 12 h, not 18.
    _log(client, owner, first, "2026-05-10", "12", start_time="06:00")
    _log(client, owner, second, "2026-05-10", "6", start_time="06:00")
    one, two = (_amounts(_costs(client, owner, block)) for block in (first, second))
    # 12 h x 500 = 6000 and 100 L x 30 = 3000, by 12 and 6 of 18 run hours.
    assert one == {"diesel": D(2000), "genset": D(4000)}
    assert two == {"diesel": D(1000), "genset": D(2000)}

    # Another day, one after the other: 4 h more on each, 8 h more on the genset.
    _log(client, owner, first, "2026-05-11", "4", start_time="06:00")
    _log(client, owner, second, "2026-05-11", "4", start_time="10:00")
    rows = _compare(client, owner, farm)["pivots"]
    assert [_amounts(row)["genset"] for row in rows] == [
        D("6153.85"),  # 20 h x 500 x 16 / 26
        D("3846.15"),
    ]
    assert sum(_amounts(row)["genset"] for row in rows) == 10000
    # Without start times, runs of one day are taken together: 5 h more, not 10.
    _log(client, owner, first, "2026-05-12", "5")
    _log(client, owner, second, "2026-05-12", "5")
    rows = _compare(client, owner, farm)["pivots"]
    assert sum(_amounts(row)["genset"] for row in rows) == 12500
    assert sum(_amounts(row)["diesel"] for row in rows) == 3000
    assert D(_page(client, owner, _farm(farm))["total_dzd"]) == 15500


def test_genset_cost_is_estimated_without_start_times(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    first = _pivot(client, farm, owner, "Pivot 1", genset)
    second = _pivot(client, farm, owner, "Pivot 2", genset)
    other = _pivot(client, farm, owner, "Pivot 3", None)
    _running(client, farm, owner, genset, "500", "2026-01-01")

    def flags(**days: object) -> dict[str, bool]:
        rows = _compare(client, owner, farm, **days)["pivots"]
        return {row["block_name"]: row["genset_estimated"] for row in rows}

    # Only one pivot ran: its hours are the genset's hours, whatever the start.
    _log(client, owner, first, "2026-05-01", "6")
    assert flags() == {"Pivot 1": False, "Pivot 2": False, "Pivot 3": False}
    _log(client, owner, first, "2026-06-10", "12", start_time="06:00")
    _log(client, owner, second, "2026-06-10", "6", start_time="06:00")
    june = {"from": "2026-06-01", "to": "2026-06-30"}
    assert flags(**june) == {"Pivot 1": False, "Pivot 2": False, "Pivot 3": False}
    whole = {"Pivot 1": True, "Pivot 2": True, "Pivot 3": False}
    assert flags() == whole  # the run of 1 May has no start time
    _log(client, owner, second, "2026-06-11", "5")
    assert flags(**june) == whole

    assert _costs(client, owner, first)["genset_estimated"] is True
    assert _page(client, owner, f"/v1/blocks/{second}")["genset_estimated"] is True
    assert _page(client, owner, f"/v1/blocks/{other}")["genset_estimated"] is False
    page = _page(client, owner, _farm(farm))
    assert page["genset_estimated"] is True
    assert {row["name"]: row["genset_estimated"] for row in page["blocks"]} == whole
    body = {"template": "pivot_costs", "format": "pdf", "language": "en"}
    period = {"from": "2026-01-01", "to": "2026-12-31"}
    made = _post_ok(client, owner, f"{_farm(farm)}/exports", {**body, **period})
    assert any("estimated for: Pivot 1, Pivot 2." in note for note in made["notes"])

    # No running cost counted, nothing estimated.
    _switches(client, farm, owner, True, False)
    assert not any(flags().values())


def _post_ok(client: TestClient, headers, url: str, body: dict) -> dict:
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_genset_link_takes_powered_machines_only(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    plough = _machine(client, farm, owner, "Plough", type="other", category="implement")
    genset = _machine(client, farm, owner, "Genset", type="other")
    block = _pivot(client, farm, owner, "Pivot 1", genset)
    now = client.get(f"/v1/blocks/{block}/pivot", headers=owner).json()
    refused = client.put(
        f"/v1/blocks/{block}/pivot",
        headers={**owner, "If-Match": str(now["version"])},
        json={"name": "Pivot 1", "genset_machine_id": plough["id"]},
    )
    assert refused.status_code == 422, refused.text
    assert refused.json()["fields"] == {"genset_machine_id": "equipment.implement_no_engine"}
    after = client.get(f"/v1/blocks/{block}/pivot", headers=owner).json()
    assert after["genset_machine_id"] == genset["id"]


def test_week_review_counts_pivot_logs_and_gensets(
    client: TestClient, db: Session, season: dict
) -> None:
    owner, farm, first = season["owner"], season["farm"], season["block"]
    second = _pivot(client, farm, owner, "Pivot 2", season["genset"])
    # The review lists finished blocks only.
    db.execute(update(Block).values(status=BlockStatus.complete))
    db.commit()
    # The week of the fertigation run and the refuel, with a run at the same time.
    _log(client, owner, second, "2026-06-16", "4")

    def review(headers, sunday_start: str) -> dict:
        found = client.get(f"{_farm(farm)}/week-review?week_start={sunday_start}", headers=headers)
        assert found.status_code == 200, found.text
        return found.json()

    def check(week: dict, sunday_start: str, saturday: str) -> None:
        """The same amounts as the pivot costs page for these seven days."""
        rows = _compare(client, owner, farm, **{"from": sunday_start, "to": saturday})["pivots"]
        shown = {row["block"]["name"]: row["cost"] for row in week["blocks"]}
        for row in rows:
            cost = shown[row["block_name"]]
            assert D(cost["total_dzd"]["value"]) == D(row["total_dzd"])
            assert cost["missing_prices"] == row["missing_prices"]
            assert cost["genset_estimated"] is row["genset_estimated"]
            pivot = _amounts(row)
            week_dzd = {key: D(value) for key, value in cost["by_category"].items()}
            assert week_dzd.get("genset") == pivot.get("genset")
            assert week_dzd.get("diesel") == pivot.get("diesel")
            assert week_dzd.get("product") == pivot.get("inputs")
        total = sum(D(row["total_dzd"]) for row in rows)
        assert D(week["farm"]["cost"]["total_dzd"]["value"]) == total

    body = review(owner, "2026-06-14")
    check(body, "2026-06-14", "2026-06-20")
    # Urea 100 kg x 120 + 102 L x 35 + 16 h x 500, the runs being on two days.
    assert D(body["farm"]["cost"]["total_dzd"]["value"]) == 12000 + 3570 + 8000
    assert body["farm"]["cost"]["genset_estimated"] is True
    assert D(body["change"]["farm"]["cost.total_dzd"]) == 23570
    # The same week seen as the week before.
    check(review(owner, "2026-06-21")["previous_week"], "2026-06-14", "2026-06-20")

    # A refuel in a week without runs belongs to no pivot, but is in the farm's total.
    _refuel(client, owner, season["genset"], "2026-07-07", "10")
    loose = review(owner, "2026-07-05")
    assert {row["cost"]["genset_counted"] for row in loose["blocks"]} == {False}
    assert D(loose["farm"]["cost"]["total_dzd"]["value"]) == 350
    assert loose["farm"]["cost"]["genset_counted"] is True

    parts = {"parts": ["growth_harvest", "pivots_gensets"], "money": ["inputs"]}
    chosen = {"all_blocks": False, "block_ids": [first]}
    member = _join(client, _invite(client, farm, owner, **parts, **chosen))
    mine = review(member, "2026-06-14")
    assert [row["block"]["id"] for row in mine["blocks"]] == [first]
    cost = mine["farm"]["cost"]
    assert cost["total_dzd"] is None
    assert D(cost["by_category"]["product"]) == 12000
    assert cost["by_category"]["diesel"] is None and cost["by_category"]["genset"] is None
    hidden = review(member, "2026-07-05")["farm"]["cost"]
    assert hidden["genset_counted"] is False


def test_farm_and_block_pages_agree_with_the_pivots(client: TestClient, season: dict) -> None:
    owner, farm, first = season["owner"], season["farm"], season["block"]
    second = _pivot(client, farm, owner, "Pivot 2", season["genset"])
    products = [{"product_id": season["urea"], "quantity": "10", "unit": "kg"}]
    # At the same time as Pivot 1's fertigation run of 12 h.
    _log(client, owner, second, "2026-06-15", "12", kind="fertigation", products=products)
    block = _post(client, owner, f"{_farm(farm)}/blocks", {"name": "Drip"})
    drip = block["id"]
    _patch(client, owner, f"/v1/blocks/{drip}", block["version"], {"net_area_ha": "10"})
    weeding = {
        "block_id": drip,
        "type": "sowing",
        "date": "2026-03-10",
        "labour": {"worker_ids": [season["ali"]["id"]], "hours_each": "2"},
    }
    _post(client, owner, f"{_farm(farm)}/operations", weeding)
    task = {
        "title": "Office",
        "status": "done",
        "hours": "1",
        "job_date": "2026-07-01",
        "done_by_worker_id": season["ali"]["id"],
    }
    _post(client, owner, f"{_farm(farm)}/tasks", task)

    def check() -> dict:
        whole = _page(client, owner, _farm(farm))
        pivots = {row["block_id"]: row for row in _compare(client, owner, farm)["pivots"]}
        assert set(pivots) == {first, second}
        for row in whole["blocks"]:
            page = _page(client, owner, f"/v1/blocks/{row['block_id']}")
            assert _sources(page) == _sources(row)
            assert D(page["total_dzd"]) == D(row["total_dzd"])
            assert sum(_sources(page).values()) == D(page["total_dzd"])
            if row["block_id"] in pivots:
                own = pivots[row["block_id"]]
                assert D(own["total_dzd"]) == D(row["total_dzd"])
                assert D(own["per_ha_dzd"]) == D(row["per_ha_dzd"]).quantize(D("0.01"))
        others = sum(D(row["total_dzd"]) for row in whole["blocks"] if row["block_id"] == drip)
        loose = D(whole["without_block"]["total_dzd"])
        assert D(whole["total_dzd"]) == (
            sum(D(row["total_dzd"]) for row in pivots.values()) + others + loose
        )
        return whole

    # Pivot 1 alone was 81770. Added: urea 10 kg x 120 = 1200, labour 2 h and 1 h x 300; the
    # genset's diesel and 36 h stay what they were, since Pivot 2 ran at the same time.
    whole = check()
    assert D(whole["total_dzd"]) == 81770 + 1200 + 600 + 300
    rows = {row["block_id"]: _sources(row) for row in whole["blocks"]}
    assert rows[first]["diesel"] == D("6052.50") and rows[second]["diesel"] == D("2017.50")
    assert rows[first]["genset"] == 13500 and rows[second]["genset"] == 4500
    assert rows[first]["product"] == 16000 + 12000 + 20000 and rows[second]["product"] == 1200
    assert rows[drip] == {"labour": D(600)}

    # Stored rates and switches apply on every page.
    _switches(client, farm, owner, True, False)
    whole = check()
    assert D(whole["total_dzd"]) == 83870 - 18000 - 5000
    _switches(client, farm, owner, True, True)
    rates = client.get(f"{_farm(farm)}/machine-rates", headers=owner).json()["rates"]
    rate = next(row for row in rates if row["machine_id"] == season["genset"]["id"])
    _patch(client, owner, f"/v1/machine-rates/{rate['id']}", 1, {"dzd_per_h": "900", "reason": "x"})
    assert D(check()["total_dzd"]) == 83870


def test_unsplit_genset_cost_stays_in_the_farm_total(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    genset = _machine(client, farm, owner, "Genset", type="other")
    first = _pivot(client, farm, owner, "Pivot 1", genset)
    _pivot(client, farm, owner, "Pivot 2", genset)
    _price(client, farm, owner, "30", "2026-01-01", resource="fuel_l")
    _refuel(client, owner, genset, "2026-05-01", "200")
    whole = _page(client, owner, _farm(farm))
    assert D(whole["total_dzd"]) == 6000
    assert _sources(whole["without_block"]) == {"diesel": D(6000)}
    page = _page(client, owner, f"/v1/blocks/{first}")
    assert page["genset_counted"] is False and D(page["total_dzd"]) == 0
    parts = {"parts": ["pivots_gensets"], "money": ["fuel_genset"]}
    chosen = {"all_blocks": False, "block_ids": [first]}
    member = _join(client, _invite(client, farm, owner, **parts, **chosen))
    assert _page(client, member, _farm(farm))["without_block"] is None


def test_farm_page_lists_only_visible_blocks_problems(client: TestClient, season: dict) -> None:
    owner, farm = season["owner"], season["farm"]
    hidden = _pivot(client, farm, owner, "Secret pivot", None)
    secret = _product(client, farm, owner, name="Secret", kind="crop_protection", unit="l")
    line = {"product_id": secret, "rate": "1", "rate_unit": "l", "rate_basis": "per_ha"}
    spray = {"block_id": hidden, "type": "crop_protection_spray", "date": "2026-04-05"}
    _post(client, owner, f"{_farm(farm)}/operations", {**spray, "products": [line]})
    kg = {**line, "product_id": season["urea"], "rate_unit": "l"}
    _post(client, owner, f"{_farm(farm)}/operations", {**spray, "products": [kg]})
    seen = _page(client, owner, _farm(farm))
    assert seen["missing_prices"] == ["Secret"] and len(seen["unit_mismatches"]) == 1
    invite = _invite(
        client, farm, owner, parts=["blocks_maps"], all_blocks=False, block_ids=[season["block"]]
    )
    page = _page(client, _join(client, invite), _farm(farm))
    assert page["missing_prices"] == [] and page["unit_mismatches"] == []
    assert page["unpriced_count"] == 0


def test_changed_product_unit_is_listed_not_an_error(client: TestClient, season: dict) -> None:
    owner, farm, block = season["owner"], season["farm"], season["block"]
    listed = client.get(f"{_farm(farm)}/products", headers=owner).json()
    rows = listed if isinstance(listed, list) else listed["products"]
    version = next(row["version"] for row in rows if row["id"] == season["urea"])
    _patch(client, owner, f"/v1/products/{season['urea']}", version, {"unit": "l"})
    pages = [
        _costs(client, owner, block),
        _page(client, owner, f"/v1/blocks/{block}"),
        _page(client, owner, _farm(farm)),
    ]
    for body in pages:
        assert D(body["total_dzd"]) == 81770 - 12000
        (row,) = body["unit_mismatches"]
        assert row["pivot_log_id"] == season["fertigation"]["id"] and row["operation_id"] is None
        assert (row["operation_unit"], row["product_unit"]) == ("kg", "l")


def test_genset_with_runs_cannot_be_deleted(client: TestClient, season: dict) -> None:
    owner, genset = season["owner"], season["genset"]
    machines = client.get(f"{_farm(season['farm'])}/machines", headers=owner).json()
    rows = machines if isinstance(machines, list) else machines["machines"]
    version = next(row["version"] for row in rows if row["id"] == genset["id"])
    headers = {**owner, "If-Match": str(version)}
    response = client.delete(f"/v1/machines/{genset['id']}", headers=headers)
    assert response.status_code == 409 and response.json()["code"] == "equipment.machine_in_use"
    assert _amounts(_costs(client, owner, season["block"]))["diesel"] == 8070


def _run(pivot: str, start_h: int, hours: str, rate: str | None = "500") -> calc.GensetRun:
    return calc.GensetRun(pivot, start_h * 3600, D(hours), None if rate is None else D(rate))


def test_genset_running_cost_and_split() -> None:
    cost = calc.genset_running_cost
    assert cost([]) == (0, 0)
    assert cost([_run("a", 0, "12"), _run("b", 0, "6")]) == (6000, 0)  # 12 h
    assert cost([_run("a", 0, "4"), _run("b", 2, "4")]) == (3000, 0)  # 6 h
    assert cost([_run("a", 0, "4"), _run("b", 10, "4")]) == (4000, 0)  # apart: 8 h
    # One pivot cannot overlap itself: its runs follow each other.
    assert cost([_run("a", 0, "4"), _run("a", 0, "4"), _run("b", 0, "8")]) == (4000, 0)
    # Hours with no rate are reported, unless a run at that moment has one.
    assert cost([_run("a", 0, "4", None), _run("b", 2, "4")]) == (2000, 2)
    # Different stored rates: the latest started run gives the rate while both run.
    assert cost([_run("a", 0, "4"), _run("b", 2, "4", "900")]) == (2 * 500 + 4 * 900, 0)
    assert calc.split_by_hours(D(100), [D(1), D(1), D(1)]) == [D("33.33"), D("33.34"), D("33.33")]
    assert calc.split_by_hours(D(100), [D(0), D(5)]) == [0, 100]
    for hours in ([D(0)], [], [D(-1), D(2)]):
        with pytest.raises(calc.CalcInputError):
            calc.split_by_hours(D(100), hours)
