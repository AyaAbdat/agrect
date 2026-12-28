"""Pivot logs, hour meter auto-add, fertigation stock, records, genset upkeep and problems."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi.testclient import TestClient

from app.core.access import route_rule
from tests.test_access_api import OWN, _invite, _join, _setup
from tests.test_pivots_api import _pivot_block, _settings

DAY = "2026-12-20"


def _q(value: Decimal, places: str) -> str:
    return str(value.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _ready_pivot(
    client: TestClient, farm, owner: dict[str, str], name: str = "Pivot 1", **settings: object
) -> dict:
    """A pivot block with flow 50 L/s, 100 % = 12 h per circle and the hour meter at 1000 h."""
    block = _pivot_block(client, farm, owner, name)
    path = f"/v1/blocks/{block['id']}/pivot"
    put = client.put(path, headers=owner, json=_settings(flow_l_s="50", **settings))
    assert put.status_code == 200, put.text
    table = client.put(
        f"{path}/calibration",
        headers={**owner, "If-Match": str(put.json()["version"])},
        json={"rows": [{"speed_pct": 100, "hours_per_circle": "12"}]},
    )
    assert table.status_code == 200, table.text
    meter = client.put(
        f"{path}/hour-meter",
        headers={**owner, "If-Match": str(table.json()["version"])},
        json={"value_h": "1000", "reason": "start"},
    )
    assert meter.status_code == 200, meter.text
    return block


def _irrigation(**extra: object) -> dict[str, object]:
    return {
        "kind": "irrigation",
        "date": DAY,
        "speed_pct": 100,
        "direction": "forward",
        "hours": "24",
        **extra,
    }


def _meter(client: TestClient, block: dict, owner: dict[str, str]) -> Decimal:
    return Decimal(
        client.get(f"/v1/blocks/{block['id']}/pivot", headers=owner).json()["hour_meter_h"]
    )


def _meter_rows(client: TestClient, block: dict, owner: dict[str, str]) -> list[dict]:
    history = client.get(f"/v1/blocks/{block['id']}/pivot/history", headers=owner).json()
    return [row for row in history if row["entity_type"] == "pivot_hour_meter_log"]


def _product(client: TestClient, farm, owner: dict[str, str], **body: object) -> str:
    created = client.post(f"/v1/farms/{farm.id}/products", headers=owner, json=body)
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_irrigation_log_calculates_circles_and_mm(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    logs = f"/v1/blocks/{block['id']}/pivot/logs"

    preview = client.post(f"{logs}/preview", headers=owner, json=_irrigation())
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["entered"] == "hours" and body["circles"] == "2.0000"
    assert body["hours_per_circle_used"] == "12.0000" and body["hours_label"] == "calibrated"
    area_m2 = Decimal(block["gross_area_ha"]) * 10000
    per_circle = Decimal(50) * Decimal(12) * 3600 / area_m2
    assert body["mm_applied"] == _q(per_circle * 2, "0.01") and body["mm_label"] == "calculated"

    # Circles entered at 60 %: hours come from the estimated 20 h per circle.
    by_circles = client.post(
        logs, headers=owner, json=_irrigation(hours=None, circles="1.5", speed_pct=60)
    )
    assert by_circles.status_code == 201, by_circles.text
    saved = by_circles.json()
    assert saved["entered"] == "circles" and saved["hours"] == "30.000"
    assert saved["hours_label"] == "estimated"
    assert saved["done_by"]["name"] is not None and saved["done_by"]["differs"] is False
    listed = client.get(logs, headers=owner).json()
    assert [row["id"] for row in listed["logs"]] == [saved["id"]]
    assert listed["hour_meter_h"] == "1030.00"

    both = client.post(logs, headers=owner, json=_irrigation(circles="1"))
    assert (
        both.status_code == 422 and both.json()["fields"]["circles"] == "pivot_log.hours_or_circles"
    )
    neither = client.post(logs, headers=owner, json=_irrigation(hours=None))
    assert neither.json()["fields"]["hours"] == "pivot_log.hours_or_circles"
    tank = client.post(logs, headers=owner, json=_irrigation(tank_fill_l="500"))
    assert tank.json()["fields"]["tank_fill_l"] == "pivot_log.tank_only_fertigation"
    speed = client.post(logs, headers=owner, json=_irrigation(speed_pct=0))
    assert speed.status_code == 422


def test_hour_meter_moves_by_the_exact_difference(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    logs = f"/v1/blocks/{block['id']}/pivot/logs"

    created = client.post(logs, headers=owner, json=_irrigation(hours="24"))
    assert created.status_code == 201, created.text
    log = created.json()
    assert created.headers["ETag"] == "1"
    assert _meter(client, block, owner) == Decimal("1024")
    rows = _meter_rows(client, block, owner)
    assert len(rows) == 1 and rows[0]["diff"] == {"hour_meter_h": ["1000", "1024"]}
    pivot = client.get(f"/v1/blocks/{block['id']}/pivot", headers=owner).json()
    assert pivot["sources"]["hour_meter_h"] == "calculated"

    missing = client.patch(f"{logs}/{log['id']}", headers=owner, json=_irrigation(hours="30"))
    assert missing.status_code == 428
    stale = client.patch(
        f"{logs}/{log['id']}", headers={**owner, "If-Match": "9"}, json=_irrigation(hours="30")
    )
    assert stale.status_code == 409
    edited = client.patch(
        f"{logs}/{log['id']}", headers={**owner, "If-Match": "1"}, json=_irrigation(hours="30")
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2
    assert _meter(client, block, owner) == Decimal("1030")
    rows = _meter_rows(client, block, owner)
    assert len(rows) == 2 and rows[0]["diff"] == {"hour_meter_h": ["1024", "1030"]}

    # Same hours again: the meter does not move and no row is written.
    same = client.patch(
        f"{logs}/{log['id']}",
        headers={**owner, "If-Match": "2"},
        json=_irrigation(hours="30", notes="checked"),
    )
    assert same.status_code == 200 and same.json()["notes"] == "checked"
    assert len(_meter_rows(client, block, owner)) == 2

    assert client.delete(f"{logs}/{log['id']}", headers=owner).status_code == 428
    deleted = client.delete(f"{logs}/{log['id']}", headers={**owner, "If-Match": "3"})
    assert deleted.status_code == 204
    assert _meter(client, block, owner) == Decimal("1000")
    rows = _meter_rows(client, block, owner)
    assert len(rows) == 3 and rows[0]["diff"] == {"hour_meter_h": ["1030", "1000"]}
    assert client.get(logs, headers=owner).json()["logs"] == []

    # A manual correction still works after automatic moves.
    version = client.get(f"/v1/blocks/{block['id']}/pivot", headers=owner).json()["version"]
    manual = client.put(
        f"/v1/blocks/{block['id']}/pivot/hour-meter",
        headers={**owner, "If-Match": str(version)},
        json={"value_h": "1200", "reason": "meter replaced"},
    )
    assert manual.status_code == 200 and manual.json()["hour_meter_h"] == "1200.00"
    assert manual.json()["sources"]["hour_meter_h"] == "entered"


def test_fertigation_takes_stock_out_and_shows_in_records(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    logs = f"/v1/blocks/{block['id']}/pivot/logs"
    urea = _product(
        client, farm, owner, name="Urea 46", kind="fertiliser", unit="kg", nutrient_n_pct="46"
    )
    uan = _product(
        client,
        farm,
        owner,
        name="UAN 32",
        kind="fertiliser",
        unit="l",
        nutrient_n_pct="32",
        density_kg_l="1.32",
    )
    unlabelled = _product(
        client, farm, owner, name="UAN no label", kind="fertiliser", unit="l", nutrient_n_pct="32"
    )
    plain = _product(client, farm, owner, name="Humic", kind="fertiliser", unit="g")
    body = {
        "kind": "fertigation",
        "date": DAY,
        "speed_pct": 100,
        "direction": "reverse",
        "hours": "12",
        "tank_fill_l": "1000",
        "products": [
            {"product_id": urea, "quantity": "100", "unit": "kg"},
            {"product_id": uan, "quantity": "20", "unit": "l"},
            {"product_id": unlabelled, "quantity": "10", "unit": "l"},
            {"product_id": plain, "quantity": "2", "unit": "kg"},
        ],
    }
    # The block has no net area yet: nutrients per ha are not enough data (no gross fallback).
    assert block["net_area_ha"] is None
    preview = client.post(f"{logs}/preview", headers=owner, json=body)
    assert preview.status_code == 200, preview.text
    early = {row["product_id"]: row for row in preview.json()["products"]}
    assert early[urea]["concentration_g_l"] == "100.00"
    assert early[urea]["n_kg_ha"] is None and early[urea]["nutrients_label"] == "not_enough_data"
    assert preview.json()["nutrients"]["n_kg_ha"] is None
    assert preview.json()["nutrients"]["label"] == "not_enough_data"

    net = client.patch(
        f"/v1/blocks/{block['id']}",
        headers={**owner, "If-Match": str(block["version"])},
        json={"net_area_ha": "40"},
    )
    assert net.status_code == 200, net.text
    created = client.post(logs, headers=owner, json=body)
    assert created.status_code == 201, created.text
    log = created.json()
    by_id = {row["product_id"]: row for row in log["products"]}
    # 100 kg in 1000 L = 100 g/L; 100 kg x 46 % / 40 ha = 1.150 kg N/ha.
    assert by_id[urea]["concentration_g_l"] == "100.00"
    assert by_id[urea]["n_kg_ha"] == "1.150"
    # 20 L x 1.32 kg/L = 26.4 kg: 26.40 g/L and 26.4 x 32 % / 40 = 0.211 kg N/ha.
    assert by_id[uan]["concentration_g_l"] == "26.40"
    assert by_id[uan]["n_kg_ha"] == "0.211"
    # Litres without a label density, and a product without analysis: not enough data.
    assert by_id[unlabelled]["concentration_g_l"] is None
    assert by_id[unlabelled]["concentration_label"] == "not_enough_data"
    assert by_id[unlabelled]["n_kg_ha"] is None
    assert by_id[unlabelled]["nutrients_label"] == "not_enough_data"
    assert by_id[plain]["concentration_g_l"] == "2.00"
    assert by_id[plain]["nutrients_label"] == "not_enough_data"
    assert log["nutrients"]["n_kg_ha"] == "1.361"
    assert log["nutrients"]["p2o5_kg_ha"] is None

    moves = [
        row
        for row in client.get(f"/v1/farms/{farm.id}/stock-moves", headers=owner).json()["moves"]
        if row["pivot_log_id"] == log["id"]
    ]
    assert {(row["product_id"], Decimal(row["qty"])) for row in moves} == {
        (urea, Decimal("-100")),
        (uan, Decimal("-20")),
        (unlabelled, Decimal("-10")),
        (plain, Decimal("-2000")),
    }
    assert all(row["kind"] == "use" and row["operation_id"] is None for row in moves)

    params = {"from": DAY, "to": DAY}
    records = client.get(f"/v1/farms/{farm.id}/records/fertiliser", headers=owner, params=params)
    assert records.status_code == 200, records.text
    rows = records.json()["records"]
    assert len(rows) == 1 and rows[0]["pivot_log_id"] == log["id"]
    assert rows[0]["operation_id"] is None and rows[0]["type"] == "pivot_fertigation"
    assert [p["name"] for p in rows[0]["products"]] == [
        "Urea 46",
        "UAN 32",
        "UAN no label",
        "Humic",
    ]
    # Records use the same net area and label density: (46 + 8.448) kg N / 40 ha.
    assert Decimal(rows[0]["n_kg_ha"]) == Decimal("54.448") / Decimal(40)
    assert Decimal(rows[0]["area_ha"]) == Decimal("40")
    summary = records.json()["summary"]
    assert summary["label"] == "calculated"
    assert Decimal(summary["n_kg_ha"]) == Decimal("54.448") / Decimal(40)

    # Edit: fewer products and less urea; the moves are rewritten.
    body["products"] = [{"product_id": urea, "quantity": "50", "unit": "kg"}]
    edited = client.patch(f"{logs}/{log['id']}", headers={**owner, "If-Match": "1"}, json=body)
    assert edited.status_code == 200, edited.text
    moves = [
        row
        for row in client.get(f"/v1/farms/{farm.id}/stock-moves", headers=owner).json()["moves"]
        if row["pivot_log_id"] == log["id"]
    ]
    assert [(row["product_id"], Decimal(row["qty"])) for row in moves] == [(urea, Decimal("-50"))]

    # A product used by a pivot log cannot be deleted (it was a 500 from the foreign key).
    in_use = client.delete(f"/v1/products/{urea}", headers={**owner, "If-Match": "1"})
    assert in_use.status_code == 409 and in_use.json()["code"] == "operations.product_in_use"

    deleted = client.delete(f"{logs}/{log['id']}", headers={**owner, "If-Match": "2"})
    assert deleted.status_code == 204
    after = client.get(f"/v1/farms/{farm.id}/stock-moves", headers=owner).json()["moves"]
    assert [row for row in after if row["pivot_log_id"] is not None] == []
    records = client.get(f"/v1/farms/{farm.id}/records/fertiliser", headers=owner, params=params)
    assert records.json()["records"] == []

    # Validation: products are required, units must match, products must be on the farm.
    no_products = client.post(logs, headers=owner, json={**body, "products": []})
    assert no_products.json()["fields"]["products"] == "pivot_log.products_required"
    wrong_unit = client.post(
        logs,
        headers=owner,
        json={**body, "products": [{"product_id": urea, "quantity": "5", "unit": "l"}]},
    )
    assert wrong_unit.json()["fields"]["products.0.unit"] == "pivot_log.unit_mismatch"
    irrigation_products = client.post(
        logs, headers=owner, json={**body, "kind": "irrigation", "tank_fill_l": None}
    )
    assert irrigation_products.json()["fields"]["products"] == "pivot_log.products_only_fertigation"
    other_user = make_user("other@agrect.app", "other-password")
    other_farm = make_farm(other_user, "Other", "36.1", "3.1")
    foreign = _product(
        client, other_farm, auth_header(other_user), name="X", kind="fertiliser", unit="kg"
    )
    stranger_product = client.post(
        logs,
        headers=owner,
        json={**body, "products": [{"product_id": foreign, "quantity": "5", "unit": "kg"}]},
    )
    assert stranger_product.json()["fields"]["products.0.product_id"] == "pivot_log.product_unknown"


def test_records_need_a_net_area_for_per_ha_values(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    """No gross-area fallback: a block without net area makes per-ha values not_enough_data."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    # Another block on the farm does have a net area; it must not hide the missing one.
    measured = _pivot_block(client, farm, owner, "Pivot measured")
    net = client.patch(
        f"/v1/blocks/{measured['id']}",
        headers={**owner, "If-Match": str(measured["version"])},
        json={"net_area_ha": "30"},
    )
    assert net.status_code == 200, net.text
    urea = _product(
        client, farm, owner, name="Urea", kind="fertiliser", unit="kg", nutrient_n_pct="46"
    )
    body = {
        "kind": "fertigation",
        "date": DAY,
        "speed_pct": 100,
        "direction": "forward",
        "hours": "12",
        "tank_fill_l": "1000",
        "products": [{"product_id": urea, "quantity": "100", "unit": "kg"}],
    }
    created = client.post(f"/v1/blocks/{block['id']}/pivot/logs", headers=owner, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["nutrients"]["n_kg_ha"] is None
    assert created.json()["nutrients"]["label"] == "not_enough_data"

    params = {"from": DAY, "to": DAY}
    records = client.get(f"/v1/farms/{farm.id}/records/fertiliser", headers=owner, params=params)
    assert records.status_code == 200, records.text
    row = records.json()["records"][0]
    assert row["area_ha"] is None and row["n_kg_ha"] is None
    assert "record.missing.net_area" in row["missing"] and row["status"] == "incomplete"
    summary = records.json()["summary"]
    assert summary["n_kg_ha"] is None and summary["label"] == "not_enough_data"
    assert Decimal(summary["area_ha"]) == Decimal("30")


def test_product_density_is_optional_and_positive(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    products = f"/v1/farms/{farm.id}/products"
    base = {"kind": "fertiliser", "unit": "l", "nutrient_n_pct": "32"}
    none = client.post(products, headers=owner, json={**base, "name": "No label"})
    assert none.status_code == 201 and none.json()["density_kg_l"] is None
    for bad in ("0", "-1.2"):
        refused = client.post(
            products, headers=owner, json={**base, "name": f"Bad {bad}", "density_kg_l": bad}
        )
        assert refused.status_code == 422
        assert refused.json()["fields"]["density_kg_l"] == "operations.density_invalid"
    patched = client.patch(
        f"/v1/products/{none.json()['id']}",
        headers={**owner, "If-Match": "1"},
        json={"density_kg_l": "1.32"},
    )
    assert patched.status_code == 200 and patched.json()["density_kg_l"] == "1.32"
    cleared = client.patch(
        f"/v1/products/{none.json()['id']}",
        headers={**owner, "If-Match": "2"},
        json={"density_kg_l": None},
    )
    assert cleared.status_code == 200 and cleared.json()["density_kg_l"] is None


def test_done_by_another_person(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    worker = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Omar", "role": "worker", "kind": "seasonal"},
    ).json()
    created = client.post(
        f"/v1/blocks/{block['id']}/pivot/logs",
        headers=owner,
        json=_irrigation(done_by_worker_id=worker["id"]),
    )
    assert created.status_code == 201, created.text
    done_by = created.json()["done_by"]
    assert done_by["worker_id"] == worker["id"] and done_by["name"] == "Omar"
    assert done_by["differs"] is True


def test_pivot_log_access(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    logs = f"/v1/blocks/{block['id']}/pivot/logs"
    log = client.post(logs, headers=owner, json=_irrigation()).json()

    mapper = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    assert client.get(logs, headers=mapper).status_code == 403
    assert client.post(logs, headers=mapper, json=_irrigation()).status_code == 403
    assert client.post(f"{logs}/preview", headers=mapper, json=_irrigation()).status_code == 403

    viewer = _join(
        client,
        _invite(
            client, farm, owner, email="v@example.com", parts=["pivots_gensets"], can_add=False
        ),
    )
    assert client.get(logs, headers=viewer).status_code == 200
    assert client.post(logs, headers=viewer, json=_irrigation()).status_code == 403
    refused = client.patch(
        f"{logs}/{log['id']}", headers={**viewer, "If-Match": "1"}, json=_irrigation()
    )
    assert refused.status_code == 403
    assert (
        client.delete(f"{logs}/{log['id']}", headers={**viewer, "If-Match": "1"}).status_code == 403
    )

    operator = _join(
        client,
        _invite(client, farm, owner, email="o@example.com", parts=["pivots_gensets"], can_add=True),
    )
    added = client.post(logs, headers=operator, json=_irrigation(hours="6"))
    assert added.status_code == 201, added.text
    # The operator's own person row, entered by the operator.
    assert added.json()["done_by"]["worker_id"] is not None
    assert added.json()["done_by"]["differs"] is False

    stranger_user = make_user("stranger@agrect.app", "stranger-password")
    make_farm(stranger_user, "Other farm", "36.1", "3.1")
    stranger = auth_header(stranger_user)
    assert client.get(logs, headers=stranger).status_code == 404
    assert client.post(logs, headers=stranger, json=_irrigation()).status_code == 404
    foreign = client.patch(
        f"{logs}/{log['id']}", headers={**stranger, "If-Match": "1"}, json=_irrigation()
    )
    assert foreign.status_code == 404

    # Another block of the same farm cannot reach this block's log.
    other = _ready_pivot(client, farm, owner, "Pivot 2")
    crossed = client.patch(
        f"/v1/blocks/{other['id']}/pivot/logs/{log['id']}",
        headers={**owner, "If-Match": "1"},
        json=_irrigation(),
    )
    assert crossed.status_code == 404 and crossed.json()["code"] == "pivot_log.not_found"


def test_pivot_log_routes_are_in_the_route_map() -> None:
    for route in ("/logs", "/logs/preview", "/logs/{log_id}"):
        assert route_rule(f"/v1/blocks/{{block_id}}/pivot{route}") == ("pivots_gensets", "add_logs")
    assert route_rule("/v1/machines/{machine_id}/upkeep") == ("pivots_gensets", "add_logs")


def _genset(client: TestClient, farm, owner: dict[str, str]) -> str:
    created = client.post(
        f"/v1/farms/{farm.id}/machines",
        headers=owner,
        json={"type": "other", "name": "Genset North"},
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_genset_upkeep_entries_carry_done_by(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    machine = _genset(client, farm, owner)
    path = f"/v1/machines/{machine}/upkeep"
    worker = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Omar", "role": "worker", "kind": "seasonal"},
    ).json()
    for body in (
        {"kind": "refuel", "date": DAY, "fuel_l": "120"},
        {"kind": "oil_change", "date": DAY, "engine_hours": "1500"},
        {"kind": "parts", "date": DAY, "parts": "Fuel filter", "done_by_worker_id": worker["id"]},
        {"kind": "repair", "date": DAY, "notes": "Starter motor"},
    ):
        saved = client.post(path, headers=owner, json=body)
        assert saved.status_code == 201, saved.text
        assert saved.json()["done_by"] is not None
    entries = client.get(path, headers=owner).json()["entries"]
    assert sorted(row["kind"] for row in entries) == ["oil_change", "parts", "refuel", "repair"]
    parts = next(row for row in entries if row["kind"] == "parts")
    assert parts["done_by"]["name"] == "Omar" and parts["done_by"]["differs"] is True
    refuel = next(row for row in entries if row["kind"] == "refuel")
    assert refuel["fuel_l"] == "120.0"

    no_litres = client.post(path, headers=owner, json={"kind": "refuel", "date": DAY})
    assert no_litres.json()["fields"]["fuel_l"] == "upkeep.fuel_required"
    litres_on_repair = client.post(
        path, headers=owner, json={"kind": "repair", "date": DAY, "fuel_l": "5"}
    )
    assert litres_on_repair.json()["fields"]["fuel_l"] == "upkeep.fuel_only_refuel"

    viewer = _join(
        client,
        _invite(
            client, farm, owner, email="v@example.com", parts=["pivots_gensets"], can_add=False
        ),
    )
    assert client.get(path, headers=viewer).status_code == 200
    assert (
        client.post(path, headers=viewer, json={"kind": "repair", "date": DAY}).status_code == 403
    )
    mapper = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    assert client.get(path, headers=mapper).status_code == 403
    stranger_user = make_user("stranger@agrect.app", "stranger-password")
    make_farm(stranger_user, "Other farm", "36.1", "3.1")
    assert client.get(path, headers=auth_header(stranger_user)).status_code == 404
    stranger_post = client.post(
        path, headers=auth_header(stranger_user), json={"kind": "repair", "date": DAY}
    )
    assert stranger_post.status_code == 404


def test_genset_problem_capture_alerts_people_with_pivots_gensets(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    machine = _genset(client, farm, owner)
    block = _ready_pivot(client, farm, owner, genset_machine_id=machine)
    plain = _ready_pivot(client, farm, owner, "Pivot 2")
    captures = f"/v1/farms/{farm.id}/captures"
    note = {"kind": "text", "category": "genset_problem", "caption": "Genset will not start"}

    without_genset = client.post(captures, headers=owner, data={**note, "block_id": plain["id"]})
    assert without_genset.status_code == 422
    assert without_genset.json()["fields"]["category"] == "capture.genset_problem_needs_genset"
    no_block = client.post(captures, headers=owner, data=note)
    assert no_block.json()["fields"]["category"] == "capture.genset_problem_needs_genset"

    operator = _join(
        client,
        _invite(client, farm, owner, email="o@example.com", parts=["pivots_gensets"], can_add=True),
    )
    other = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    created = client.post(captures, headers=operator, data={**note, "block_id": block["id"]})
    assert created.status_code == 201, created.text
    capture = created.json()
    assert capture["review_status"] == "pending"

    alerts = client.get(f"/v1/farms/{farm.id}/alerts", headers=owner).json()["alerts"]
    genset = [row for row in alerts if row["kind"] == "genset_problem"]
    assert len(genset) == 1
    assert genset[0]["message_code"] == "alert.genset_problem"
    assert genset[0]["block_id"] == block["id"] and genset[0]["severity"] == "warning"
    assert genset[0]["params"]["link"] == f"/team/machines/{machine}"
    assert genset[0]["params"]["machine"] == "Genset North"

    mine = client.get(f"/v1/farms/{farm.id}/alerts", headers=operator).json()["alerts"]
    assert [row["kind"] for row in mine if row["kind"] == "genset_problem"] == ["genset_problem"]
    hidden = client.get(f"/v1/farms/{farm.id}/alerts", headers=other).json()["alerts"]
    assert [row for row in hidden if row["kind"] == "genset_problem"] == []
    owner_count = client.get(f"/v1/farms/{farm.id}/alerts/count", headers=owner).json()
    other_count = client.get(f"/v1/farms/{farm.id}/alerts/count", headers=other).json()
    assert owner_count["warning"] == other_count["warning"] + 1
    acked = client.post(
        f"/v1/farms/{farm.id}/alerts/{genset[0]['id']}/acknowledge",
        headers={**other, "If-Match": str(genset[0]["version"])},
    )
    assert acked.status_code == 404

    # Reviewing the note resolves the alert.
    reviewed = client.patch(
        f"{captures}/{capture['id']}",
        headers={**owner, "If-Match": str(capture["version"])},
        json={"review_status": "reviewed"},
    )
    assert reviewed.status_code == 200, reviewed.text
    alerts = client.get(f"/v1/farms/{farm.id}/alerts", headers=owner).json()["alerts"]
    assert [row for row in alerts if row["kind"] == "genset_problem"] == []


def test_saved_logs_keep_the_values_used_at_save_time(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    """Later product or block edits leave a saved log alone; editing the log re-takes them."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _ready_pivot(client, farm, owner)
    net = client.patch(
        f"/v1/blocks/{block['id']}",
        headers={**owner, "If-Match": str(block["version"])},
        json={"net_area_ha": "40"},
    )
    assert net.status_code == 200, net.text
    uan = _product(
        client,
        farm,
        owner,
        name="UAN 32",
        kind="fertiliser",
        unit="l",
        nutrient_n_pct="32",
        density_kg_l="1.32",
    )
    logs = f"/v1/blocks/{block['id']}/pivot/logs"
    body = {
        "kind": "fertigation",
        "date": DAY,
        "speed_pct": 100,
        "direction": "forward",
        "hours": "12",
        "tank_fill_l": "1000",
        "products": [{"product_id": uan, "quantity": "20", "unit": "l"}],
    }
    created = client.post(logs, headers=owner, json=body)
    assert created.status_code == 201, created.text
    log = created.json()
    # 20 L x 1.32 = 26.4 kg: 26.40 g/L; 26.4 x 32 % / 40 ha = 0.211 kg N/ha.
    assert log["products"][0]["concentration_g_l"] == "26.40"
    assert log["nutrients"]["n_kg_ha"] == "0.211"
    assert Decimal(log["nutrients"]["area_ha"]) == 40
    mm = log["mm_applied"]

    # The label and the block change after the save.
    product = client.patch(
        f"/v1/products/{uan}",
        headers={**owner, "If-Match": "1"},
        json={"density_kg_l": "1.10", "nutrient_n_pct": "30"},
    )
    assert product.status_code == 200, product.text
    version = client.get(f"/v1/blocks/{block['id']}", headers=owner).json()["version"]
    block_edit = client.patch(
        f"/v1/blocks/{block['id']}",
        headers={**owner, "If-Match": str(version)},
        json={"net_area_ha": "20"},
    )
    assert block_edit.status_code == 200, block_edit.text

    old = client.get(logs, headers=owner).json()["logs"][0]
    assert old["products"][0]["concentration_g_l"] == "26.40"
    assert old["nutrients"]["n_kg_ha"] == "0.211"
    assert Decimal(old["nutrients"]["area_ha"]) == 40
    assert old["mm_applied"] == mm
    params = {"from": DAY, "to": DAY}
    row = client.get(
        f"/v1/farms/{farm.id}/records/fertiliser", headers=owner, params=params
    ).json()["records"][0]
    assert Decimal(row["area_ha"]) == Decimal("40")
    assert Decimal(row["n_kg_ha"]) == Decimal("8.448") / Decimal(40)

    # Editing the log itself takes the current values: 20 x 1.10 = 22 kg; 22 x 30 % / 20 ha.
    edited = client.patch(f"{logs}/{log['id']}", headers={**owner, "If-Match": "1"}, json=body)
    assert edited.status_code == 200, edited.text
    new = edited.json()
    assert new["products"][0]["concentration_g_l"] == "22.00"
    assert new["nutrients"]["n_kg_ha"] == "0.330"
    assert Decimal(new["nutrients"]["area_ha"]) == 20
    row = client.get(
        f"/v1/farms/{farm.id}/records/fertiliser", headers=owner, params=params
    ).json()["records"][0]
    assert Decimal(row["area_ha"]) == Decimal("20")
    assert Decimal(row["n_kg_ha"]) == Decimal("6.6") / Decimal(20)


def test_start_time_is_read_in_the_farm_time_zone(
    client: TestClient, db, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    farm.timezone = "Africa/Algiers"  # UTC+1 all year
    db.commit()
    block = _ready_pivot(client, farm, owner)
    logs = f"/v1/blocks/{block['id']}/pivot/logs"
    created = client.post(logs, headers=owner, json=_irrigation(start_time="06:30"))
    assert created.status_code == 201, created.text
    log = created.json()
    assert log["start_time"] == "06:30"
    assert datetime.fromisoformat(log["start_at"]) == datetime(2026, 12, 20, 5, 30, tzinfo=UTC)
    listed = client.get(logs, headers=owner).json()["logs"][0]
    assert listed["start_time"] == "06:30"

    # Just after midnight in Algiers is still the previous evening in UTC.
    late = client.post(logs, headers=owner, json=_irrigation(start_time="00:15", hours="1")).json()
    assert datetime.fromisoformat(late["start_at"]) == datetime(2026, 12, 19, 23, 15, tzinfo=UTC)
    assert late["start_time"] == "00:15"

    no_time = client.post(logs, headers=owner, json=_irrigation(hours="1")).json()
    assert no_time["start_at"] is None and no_time["start_time"] is None
    for bad in ("25:00", "6:30", "06:61", "06:30:00"):
        refused = client.post(logs, headers=owner, json=_irrigation(start_time=bad))
        assert refused.status_code == 422, bad
