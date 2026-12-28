"""Center pivots (D-127): circle blocks, settings, calibration, speed, hour meter, history."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.access import route_rule
from tests.test_access_api import OWN, _invite, _join, _setup
from tests.test_registry_block_flow import _crop_id

CENTER = {"lat": "36.000000", "lon": "3.000000"}
# About 400 m east of the center.
EDGE = {"lat": "36.000000", "lon": "3.004446"}


def _pivot_block(client: TestClient, farm, headers: dict[str, str], name: str = "Pivot 1") -> dict:
    created = client.post(
        f"/v1/farms/{farm.id}/blocks",
        headers=headers,
        json={
            "name": name,
            "shape": "circle",
            "center": CENTER,
            "edge": EDGE,
            "irrigation_kind": "pivot",
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def _settings(**extra: object) -> dict[str, object]:
    return {"name": "North pivot", "default_direction": "forward", **extra}


def test_circle_block_radius_and_area_come_from_postgis(
    client: TestClient, db: Session, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    assert block["shape"] == "circle" and block["irrigation_kind"] == "pivot"
    assert block["center"] == {"lat": "36.000000", "lon": "3.000000"}
    assert block["sources"]["radius_m"] == "calculated"

    expected = db.execute(
        text(
            "SELECT CAST(ST_Distance(c, e) AS numeric(10, 2)) AS radius_m, "
            "ST_Area(ST_Buffer(c, CAST(ST_Distance(c, e) AS numeric(10, 2))::float8)) / 10000 "
            "AS area_ha FROM (SELECT "
            "ST_SetSRID(ST_MakePoint(3.0, 36.0), 4326)::geography AS c, "
            "ST_SetSRID(ST_MakePoint(3.004446, 36.0), 4326)::geography AS e) AS p"
        )
    ).one()
    assert Decimal(block["radius_m"]) == Decimal(str(expected.radius_m))
    area = Decimal(str(expected.area_ha)).quantize(Decimal("0.01"))
    assert Decimal(block["gross_area_ha"]).quantize(Decimal("0.01")) == area
    assert block["outline"]["type"] == "Polygon"

    # Moving the edge redraws the circle; the history names the changed fields.
    moved = client.patch(
        f"/v1/blocks/{block['id']}",
        headers={**owner, "If-Match": str(block["version"])},
        json={"center": CENTER, "edge": {"lat": "36.000000", "lon": "3.002223"}},
    )
    assert moved.status_code == 200, moved.text
    assert Decimal(moved.json()["radius_m"]) < Decimal(block["radius_m"])
    fields = client.get(f"/v1/blocks/{block['id']}/history", headers=owner).json()[0]
    assert {"outline", "gross_area_ha", "radius_m"} <= set(fields["changed_fields"])


def test_circle_inputs_are_checked(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    path = f"/v1/farms/{farm.id}/blocks"
    no_edge = client.post(
        path, headers=owner, json={"name": "A", "shape": "circle", "center": CENTER}
    )
    assert no_edge.status_code == 422
    assert no_edge.json()["fields"]["edge"] == "block.circle_edge_required"
    same = client.post(
        path, headers=owner, json={"name": "B", "shape": "circle", "center": CENTER, "edge": CENTER}
    )
    assert same.json()["fields"]["edge"] == "block.circle_radius_zero"
    square = {"type": "Polygon", "coordinates": [[[3, 36], [3.001, 36], [3.001, 36.001], [3, 36]]]}
    both = client.post(
        path,
        headers=owner,
        json={"name": "C", "shape": "circle", "center": CENTER, "edge": EDGE, "outline": square},
    )
    assert both.json()["fields"]["outline"] == "block.circle_outline_not_allowed"


def test_drip_on_a_pivot_block_is_refused(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    for system in ("drip", "subsurface_drip"):
        refused = client.put(
            f"/v1/blocks/{block['id']}/irrigation-layout",
            headers={**owner, "If-Match": str(block["version"])},
            json={"system": system, "entry_mode": "typed_flow", "typed_flow_m3h": "50"},
        )
        assert refused.status_code == 422, refused.text
        assert refused.json()["fields"]["system"] == "pivot.no_drip"

    # A drip block with a drip layout cannot become a pivot.
    drip = client.post(f"/v1/farms/{farm.id}/blocks", headers=owner, json={"name": "Drip"}).json()
    layout = client.put(
        f"/v1/blocks/{drip['id']}/irrigation-layout",
        headers={**owner, "If-Match": str(drip["version"])},
        json={"system": "drip", "entry_mode": "typed_flow", "typed_flow_m3h": "50"},
    )
    assert layout.status_code == 200, layout.text
    switch = client.patch(
        f"/v1/blocks/{drip['id']}",
        headers={**owner, "If-Match": str(layout.json()["version"])},
        json={"irrigation_kind": "pivot"},
    )
    assert switch.status_code == 422
    assert switch.json()["fields"]["irrigation_kind"] == "pivot.no_drip"


def test_settings_calibration_speed_hour_meter_and_history(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    path = f"/v1/blocks/{block['id']}/pivot"
    assert client.get(path, headers=owner).status_code == 404

    created = client.put(path, headers=owner, json=_settings(flow_l_s="50"))
    assert created.status_code == 200, created.text
    version = created.json()["version"]
    assert version == 1 and created.json()["flow_l_s"] == "50.000"

    stale = client.put(path, headers={**owner, "If-Match": "0"}, json=_settings(flow_l_s="60"))
    assert stale.status_code == 409
    assert client.put(path, headers=owner, json=_settings(flow_l_s="60")).status_code == 428
    changed = client.put(
        path,
        headers={**owner, "If-Match": str(version)},
        json=_settings(flow_l_s="55", end_gun=True, reason="new nozzles"),
    )
    assert changed.status_code == 200, changed.text
    version = changed.json()["version"]

    empty_speed = client.get(f"{path}/speed", headers=owner, params={"pct": 60}).json()
    assert empty_speed["label"] == "not_enough_data" and empty_speed["hours_per_circle"] is None

    table = client.put(
        f"{path}/calibration",
        headers={**owner, "If-Match": str(version)},
        json={"rows": [{"speed_pct": 100, "hours_per_circle": "12"}]},
    )
    assert table.status_code == 200, table.text
    version = table.json()["version"]
    duplicate = client.put(
        f"{path}/calibration",
        headers={**owner, "If-Match": str(version)},
        json={"rows": [{"speed_pct": 50, "hours_per_circle": "24"}] * 2},
    )
    assert duplicate.json()["fields"]["rows"] == "pivot.duplicate_speed"

    estimated = client.get(f"{path}/speed", headers=owner, params={"pct": 60}).json()
    assert estimated["label"] == "estimated"
    assert Decimal(estimated["hours_per_circle"]) == Decimal("20.00")
    assert estimated["can_add_to_calibration"] is True
    calibrated = client.get(f"{path}/speed", headers=owner, params={"pct": 100}).json()
    assert calibrated["label"] == "calibrated" and calibrated["can_add_to_calibration"] is False
    area_m2 = Decimal(block["gross_area_ha"]) * 10000
    expected_mm_h = (Decimal("55") * 3600 / area_m2).quantize(Decimal("0.01"))
    assert Decimal(calibrated["mm_per_h"]).quantize(Decimal("0.01")) == expected_mm_h
    out_of_range = client.get(f"{path}/speed", headers=owner, params={"pct": 0})
    assert out_of_range.status_code == 422

    no_reason = client.put(
        f"{path}/hour-meter",
        headers={**owner, "If-Match": str(version)},
        json={"value_h": "1520.5", "reason": " "},
    )
    assert no_reason.json()["fields"]["reason"] == "record.reason_required"
    meter = client.put(
        f"{path}/hour-meter",
        headers={**owner, "If-Match": str(version)},
        json={"value_h": "1520.5", "reason": "meter replaced"},
    )
    assert meter.status_code == 200, meter.text
    assert meter.json()["hour_meter_h"] == "1520.50" and meter.json()["hour_meter_set_at"]

    history = client.get(f"{path}/history", headers=owner).json()
    assert [row["entity_type"] for row in history] == [
        "pivot_hour_meter",
        "pivot_calibration",
        "pivot",
        "pivot",
    ]
    assert history[0]["diff"] == {"hour_meter_h": [None, "1520.5"]}
    assert history[0]["reason"] == "meter replaced"
    assert history[0]["user_name"]
    assert history[1]["diff"] == {"speed_100": [None, "12"]}
    assert history[2]["diff"] == {"end_gun": [None, True], "flow_l_s": ["50", "55"]}
    assert history[2]["changed_fields"] == ["end_gun", "flow_l_s"]
    assert history[2]["reason"] == "new nozzles"
    assert history[3]["diff"]["name"] == [None, "North pivot"]


def test_settings_need_a_pivot_block_and_a_farm_genset(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    drip = client.post(f"/v1/farms/{farm.id}/blocks", headers=owner, json={"name": "Drip"}).json()
    refused = client.put(f"/v1/blocks/{drip['id']}/pivot", headers=owner, json=_settings())
    assert refused.json()["fields"]["irrigation_kind"] == "pivot.not_a_pivot"
    block = _pivot_block(client, farm, owner)
    unknown = client.put(
        f"/v1/blocks/{block['id']}/pivot",
        headers=owner,
        json=_settings(genset_machine_id="00000000-0000-0000-0000-000000000001"),
    )
    assert unknown.json()["fields"]["genset_machine_id"] == "pivot.genset_not_found"
    negative = client.put(
        f"/v1/blocks/{block['id']}/pivot", headers=owner, json=_settings(flow_l_s="0")
    )
    assert negative.status_code == 422


def test_pivot_access(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    path = f"/v1/blocks/{block['id']}/pivot"
    version = client.put(path, headers=owner, json=_settings(flow_l_s="50")).json()["version"]

    mapper = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    for route in ("", "/calibration", "/history"):
        denied = client.get(f"{path}{route}", headers=mapper)
        assert denied.status_code == 403 and denied.json()["code"] == "access.denied"
    assert client.get(f"{path}/speed", headers=mapper, params={"pct": 50}).status_code == 403
    write = client.put(path, headers={**mapper, "If-Match": str(version)}, json=_settings())
    assert write.status_code == 403

    viewer = _join(
        client,
        _invite(
            client, farm, owner, email="v@example.com", parts=["pivots_gensets"], can_add=False
        ),
    )
    assert client.get(path, headers=viewer).status_code == 200
    speed = client.get(f"{path}/speed", headers=viewer, params={"pct": 50}).json()
    assert speed["can_add_to_calibration"] is False
    for route, body in (
        ("", _settings()),
        ("/calibration", {"rows": []}),
        ("/hour-meter", {"value_h": "1", "reason": "x"}),
    ):
        refused = client.put(
            f"{path}{route}", headers={**viewer, "If-Match": str(version)}, json=body
        )
        assert refused.status_code == 403, route

    stranger_user = make_user("stranger@agrect.app", "stranger-password")
    make_farm(stranger_user, "Other farm", "36.1", "3.1")
    stranger = auth_header(stranger_user)
    assert client.get(path, headers=stranger).status_code == 404
    foreign = client.put(path, headers={**stranger, "If-Match": str(version)}, json=_settings())
    assert foreign.status_code == 404


def test_pivot_routes_are_in_the_route_map() -> None:
    for route in ("", "/calibration", "/speed", "/hour-meter", "/history"):
        assert route_rule(f"/v1/blocks/{{block_id}}/pivot{route}") == ("pivots_gensets", None)


def test_area_equals_st_area_of_the_stored_buffer(
    client: TestClient, db: Session, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    stored = db.execute(
        text(
            "SELECT CAST(ST_Area(CAST(outline AS geography)) / 10000 AS numeric(12, 4)) AS area, "
            "CAST(ST_Area(ST_Buffer(CAST(center AS geography), CAST(radius_m AS float8))) "
            "/ 10000 AS numeric(12, 4)) AS buffer_area FROM block WHERE id = :id"
        ),
        {"id": block["id"]},
    ).one()
    # Gross area = ST_Area of the stored outline = ST_Area of the stored center's buffer.
    assert Decimal(block["gross_area_ha"]) == Decimal(str(stored.area))
    assert Decimal(str(stored.area)) == Decimal(str(stored.buffer_area))


def test_speed_without_flow_gives_hours_and_null_mm(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    path = f"/v1/blocks/{block['id']}/pivot"
    version = client.put(path, headers=owner, json=_settings()).json()["version"]
    client.put(
        f"{path}/calibration",
        headers={**owner, "If-Match": str(version)},
        json={"rows": [{"speed_pct": 100, "hours_per_circle": "12"}]},
    )
    for pct, hours in ((60, "20.00"), (100, "12.00")):
        out = client.get(f"{path}/speed", headers=owner, params={"pct": pct}).json()
        assert out["hours_per_circle"] == hours
        assert out["mm_per_circle"] is None and out["mm_per_h"] is None
        assert out["label"] == "not_enough_data"
    assert client.get(f"{path}/speed", headers=owner, params={"pct": 60}).json()[
        "can_add_to_calibration"
    ]


def _plant(client: TestClient, block_id: str, owner: dict[str, str], version: int) -> int:
    planted = client.put(
        f"/v1/blocks/{block_id}/plantings",
        headers={**owner, "If-Match": str(version)},
        json={
            "plantings": [
                {"density_input": "density", "row_spacing_m": "0.75", "trees_per_ha": 70000}
            ]
        },
    )
    assert planted.status_code == 200, planted.text
    return planted.json()["version"]


def _sow(
    client: TestClient, block_id: str, owner: dict[str, str], version: int, year: int | None
) -> int:
    """A sowing as the pivot flow saves it: variety and year only, no density (P4 not merged)."""
    sown = client.put(
        f"/v1/blocks/{block_id}/plantings",
        headers={**owner, "If-Match": str(version)},
        json={"plantings": [{"planting_year": year}]},
    )
    assert sown.status_code == 200, sown.text
    return sown.json()["version"]


def test_pivot_block_completes_without_drip_layout_or_rows(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    block_id = block["id"]
    patched = client.patch(
        f"/v1/blocks/{block_id}",
        headers={**owner, "If-Match": str(block["version"])},
        json={"crop_id": _crop_id(client, owner), "net_area_ha": "40"},
    )
    assert patched.status_code == 200, patched.text
    # Crop + sowing year, no planting density: enough for a pivot block (seeding rate is P4).
    version = _sow(client, block_id, owner, patched.json()["version"], 2026)

    missing = client.post(
        f"/v1/blocks/{block_id}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert missing.status_code == 422
    assert missing.json()["fields"] == {"pivot": "pivot.settings_required"}

    client.put(f"/v1/blocks/{block_id}/pivot", headers=owner, json=_settings())
    done = client.post(
        f"/v1/blocks/{block_id}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "complete"


def test_pivot_block_needs_the_sowing_year(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _pivot_block(client, farm, owner)
    block_id = block["id"]
    patched = client.patch(
        f"/v1/blocks/{block_id}",
        headers={**owner, "If-Match": str(block["version"])},
        json={"crop_id": _crop_id(client, owner), "net_area_ha": "40"},
    )
    version = _sow(client, block_id, owner, patched.json()["version"], None)
    client.put(f"/v1/blocks/{block_id}/pivot", headers=owner, json=_settings())
    refused = client.post(
        f"/v1/blocks/{block_id}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert refused.status_code == 422
    assert refused.json()["fields"] == {"planting": "pivot.sowing_year_required"}

    version = _sow(client, block_id, owner, version, 2026)
    done = client.post(
        f"/v1/blocks/{block_id}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "complete"


def test_drip_block_without_density_is_still_incomplete(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    """The pivot rule does not leak to drip blocks: crop + year without density is not enough."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    created = client.post(
        f"/v1/farms/{farm.id}/blocks",
        headers=owner,
        json={
            "name": "Drip",
            "shape": "circle",
            "center": CENTER,
            "edge": EDGE,
            "net_area_ha": "40",
            "crop_id": _crop_id(client, owner),
        },
    ).json()
    assert created["irrigation_kind"] == "drip"
    version = _sow(client, created["id"], owner, created["version"], 2026)
    refused = client.post(
        f"/v1/blocks/{created['id']}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert refused.status_code == 422
    assert refused.json()["fields"]["planting"] == "planting.spacing_required"


def test_drip_block_still_needs_layout_and_rows(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    created = client.post(
        f"/v1/farms/{farm.id}/blocks",
        headers=owner,
        json={
            "name": "Drip",
            "shape": "circle",
            "center": CENTER,
            "edge": EDGE,
            "net_area_ha": "40",
            "crop_id": _crop_id(client, owner),
        },
    ).json()
    assert created["irrigation_kind"] == "drip"
    version = _plant(client, created["id"], owner, created["version"])
    refused = client.post(
        f"/v1/blocks/{created['id']}/complete", headers={**owner, "If-Match": str(version)}
    )
    assert refused.status_code == 422
    assert refused.json()["fields"] == {
        "irrigation_layout": "irrigation.layout_incomplete",
        "rows_total": "block.rows_required",
    }
