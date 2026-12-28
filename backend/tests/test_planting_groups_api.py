"""Planting fields by crop group and the cuts log of perennial forage (D-134)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.catalog.loader import load_catalog
from app.modules.registry.models import RecordVersion
from tests.test_access_api import OWN, _invite, _join, _setup

NOT_FOR_GROUP = "planting.field_not_for_group"

# One valid value for every group field.
VALUES: dict[str, object] = {
    "rootstock": "MM106",
    "density_input": "spacing",
    "row_spacing_m": "4.00",
    "tree_spacing_m": "1.50",
    "trees_per_ha": 1600,
    "trees_count": 500,
    "sowing_date": "2025-11-15",
    "seeding_rate_kg_ha": "150",
    "planting_date_mode": "exact",
    "planting_date": "2020-02-10",
    "forage_cycle": "perennial",
    "establishment_year": 2024,
    "vegetable_setting": "greenhouse",
    "establishment": "transplanting",
    "transplant_date": "2026-03-20",
    "plants_per_ha": 30000,
    "plant_spacing_m": "0.40",
}
TREE = {
    "rootstock",
    "density_input",
    "row_spacing_m",
    "tree_spacing_m",
    "trees_per_ha",
    "trees_count",
    "planting_date_mode",
    "planting_date",
}
ACCEPTED = {
    "wheat": {"sowing_date", "seeding_rate_kg_ha"},
    "olive": TREE,
    "alfalfa": {"forage_cycle", "sowing_date", "seeding_rate_kg_ha", "establishment_year"},
    "tomato": {
        "vegetable_setting",
        "establishment",
        "sowing_date",
        "seeding_rate_kg_ha",
        "transplant_date",
        "plants_per_ha",
        "row_spacing_m",
        "plant_spacing_m",
    },
    "sugar_beet": {"sowing_date", "seeding_rate_kg_ha", "plants_per_ha"},
}


def _crops(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    load_catalog()
    rows = client.get("/v1/catalog/crops", headers=headers).json()
    return {row["code"]: row["id"] for row in rows}


def _block(
    client: TestClient, farm, headers: dict[str, str], crop: str | None, name: str = "Field"
) -> dict:
    crops = _crops(client, headers)
    body = {"name": name, "net_area_ha": None}
    if crop is not None:
        body["crop_id"] = crops[crop]
    created = client.post(f"/v1/farms/{farm.id}/blocks", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


def _put(client: TestClient, headers: dict[str, str], block: dict, planting: dict):
    current = client.get(f"/v1/blocks/{block['id']}", headers=headers).json()
    return client.put(
        f"/v1/blocks/{block['id']}/plantings",
        headers={**headers, "If-Match": str(current["version"])},
        json={"plantings": [planting]},
    )


@pytest.mark.parametrize("crop", sorted(ACCEPTED))
def test_each_group_accepts_only_its_fields(
    client: TestClient, make_user, make_farm, auth_header: OWN, crop: str
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, crop)

    # Optional fields empty: saves.
    empty = _put(client, owner, block, {})
    assert empty.status_code == 200, empty.text

    for field, value in VALUES.items():
        refused = _put(client, owner, block, {field: value})
        fields = refused.json().get("fields", {})
        if field in ACCEPTED[crop]:
            assert fields.get(f"plantings.0.{field}") != NOT_FOR_GROUP, field
        else:
            assert refused.status_code == 422, field
            assert fields[f"plantings.0.{field}"] == NOT_FOR_GROUP


def test_cereal_saves_date_and_rate_and_fills_the_year(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "wheat")
    assert block["crop"]["group"] == "cereal"
    saved = _put(client, owner, block, {"sowing_date": "2025-11-15", "seeding_rate_kg_ha": "152.5"})
    assert saved.status_code == 200, saved.text
    planting = saved.json()["plantings"][0]
    assert planting["sowing_date"] == "2025-11-15"
    assert planting["planting_year"] == 2025
    assert planting["seeding_rate_kg_ha"] == "152.50"
    assert planting["sources"]["seeding_rate_kg_ha"] == "entered"
    assert planting["trees_per_ha"] is None and planting["planting_date_mode"] is None

    for body, field, code in (
        ({"sowing_date": "2025-11-15", "planting_year": 2024}, "planting_year", "year_mismatch"),
        ({"sowing_date": "1900-01-01"}, "sowing_date", "date_out_of_range"),
        ({"seeding_rate_kg_ha": "99999999"}, "seeding_rate_kg_ha", "value_too_large"),
    ):
        refused = _put(client, owner, block, body)
        assert refused.status_code == 422
        assert refused.json()["fields"] == {f"plantings.0.{field}": f"planting.{code}"}
    for rate in ("0", "-5", "0.001"):
        refused = _put(client, owner, block, {"seeding_rate_kg_ha": rate})
        assert refused.json()["fields"] == {
            "plantings.0.seeding_rate_kg_ha": "registry.seeding_rate_kg_ha_must_be_positive"
        }


def test_only_trees_have_a_training_system(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    crops = _crops(client, owner)
    systems = client.get(
        f"/v1/catalog/crops/{crops['olive']}/training-systems", headers=owner
    ).json()
    for field, value in (("training_other", "Pergola"), ("training_system_id", systems[0]["id"])):
        refused = client.post(
            f"/v1/farms/{farm.id}/blocks",
            headers=owner,
            json={"name": "Wheat", "crop_id": crops["wheat"], field: value},
        )
        assert refused.status_code == 422
        assert refused.json()["fields"] == {field: NOT_FOR_GROUP}

    block = _block(client, farm, owner, "wheat")
    path = f"/v1/blocks/{block['id']}"
    head = {**owner, "If-Match": str(block["version"])}
    refused = client.patch(path, headers=head, json={"training_other": "Pergola"})
    assert refused.json()["fields"] == {"training_other": NOT_FOR_GROUP}
    assert client.patch(path, headers=head, json={"training_other": None}).status_code == 200


def test_tree_dates_by_season_or_exact(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "olive")
    spacing = {"density_input": "spacing", "row_spacing_m": "3.00", "tree_spacing_m": "1.50"}
    by_season = _put(client, owner, block, {**spacing, "planting_year": 2019, "rootstock": "X"})
    planting = by_season.json()["plantings"][0]
    assert planting["planting_date_mode"] == "season" and planting["planting_year"] == 2019
    assert planting["trees_per_ha"] == 2222 and planting["rootstock"] == "X"

    exact = _put(
        client,
        owner,
        block,
        {**spacing, "planting_date_mode": "exact", "planting_date": "2020-02-10"},
    ).json()["plantings"][0]
    assert exact["planting_date"] == "2020-02-10" and exact["planting_year"] == 2020
    refused = _put(
        client, owner, block, {"planting_date_mode": "season", "planting_date": "2020-02-10"}
    )
    assert refused.json()["fields"] == {"plantings.0.planting_date": "planting.needs_exact_date"}


def test_vegetable_density_from_spacing_or_typed(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "tomato")
    base = {
        "vegetable_setting": "greenhouse",
        "establishment": "transplanting",
        "transplant_date": "2026-03-20",
    }
    spaced = _put(
        client, owner, block, {**base, "row_spacing_m": "0.75", "plant_spacing_m": "0.25"}
    )
    assert spaced.status_code == 200, spaced.text
    planting = spaced.json()["plantings"][0]
    assert planting["plant_density_plants_ha"] == "53333"
    assert planting["sources"]["plant_density_plants_ha"] == "calculated"
    assert planting["plants_per_ha"] is None and planting["planting_year"] == 2026

    typed = _put(client, owner, block, {**base, "plants_per_ha": 30000}).json()["plantings"][0]
    assert typed["plants_per_ha"] == 30000 and typed["plant_density_plants_ha"] is None
    assert typed["sources"]["plants_per_ha"] == "entered"
    # One spacing alone never blocks saving; the density stays unknown.
    partial = _put(client, owner, block, {**base, "row_spacing_m": "0.75"})
    assert partial.status_code == 200
    assert partial.json()["plantings"][0]["plant_density_plants_ha"] is None

    for body, field, code in (
        ({**base, "plants_per_ha": 1, "row_spacing_m": "1"}, "plants_per_ha", "plants_or_spacing"),
        ({**base, "seeding_rate_kg_ha": "3"}, "seeding_rate_kg_ha", "needs_direct_seeding"),
        (
            {"establishment": "direct_seeding", "transplant_date": "2026-03-20"},
            "transplant_date",
            "needs_transplanting",
        ),
    ):
        refused = _put(client, owner, block, body)
        assert refused.status_code == 422
        assert refused.json()["fields"] == {f"plantings.0.{field}": f"planting.{code}"}


def test_plant_density_preview(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    _farm, owner = _setup(make_user, make_farm, auth_header)
    path = "/v1/calc/registry/planting"
    body = {"mode": "plants", "row_spacing_m": "0.75", "plant_spacing_m": "0.25"}
    out = client.post(path, headers=owner, json=body).json()
    assert out["plant_density_plants_ha"] == "53333" and out["source"] == "calculated"
    out = client.post(path, headers=owner, json={"mode": "plants", "row_spacing_m": "1"}).json()
    assert out["plant_density_plants_ha"] is None
    zero = client.post(path, headers=owner, json={**body, "plant_spacing_m": "0"})
    assert zero.json()["fields"] == {"plant_spacing_m": "registry.plant_spacing_m_must_be_positive"}


def test_industrial_takes_kg_or_plants(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "sugar_beet")
    assert _put(client, owner, block, {"seeding_rate_kg_ha": "4"}).status_code == 200
    assert _put(client, owner, block, {"plants_per_ha": 90000}).status_code == 200
    both = _put(client, owner, block, {"plants_per_ha": 90000, "seeding_rate_kg_ha": "4"})
    assert both.json()["fields"] == {"plantings.0.plants_per_ha": "planting.rate_or_plants"}


def test_changing_the_group_clears_foreign_fields_and_keeps_them_in_history(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "olive")
    planted = _put(
        client,
        owner,
        block,
        {
            "planting_year": 2019,
            "rootstock": "X",
            "density_input": "spacing",
            "row_spacing_m": "3.00",
            "tree_spacing_m": "1.50",
        },
    ).json()
    crops = _crops(client, owner)
    path = f"/v1/blocks/{block['id']}"
    # Same group: nothing is cleared.
    apple = client.patch(
        path,
        headers={**owner, "If-Match": str(planted["version"])},
        json={"crop_id": crops["apple"]},
    ).json()
    assert apple["plantings"][0]["rootstock"] == "X"
    wheat = client.patch(
        path,
        headers={**owner, "If-Match": str(apple["version"])},
        json={"crop_id": crops["wheat"]},
    ).json()
    planting = wheat["plantings"][0]
    assert planting["planting_year"] == 2019
    for field in ("rootstock", "density_input", "row_spacing_m", "tree_spacing_m", "trees_per_ha"):
        assert planting[field] is None, field
    diff = client.get(f"{path}/history", headers=owner).json()[0]["diff"]
    assert diff["planting.0.rootstock"] == ["X", None]
    assert diff["planting.0.row_spacing_m"] == ["3.00", None]


def test_numbers_of_the_old_crop_do_not_pass_to_another_group(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    crops = _crops(client, owner)
    varieties = client.get(f"/v1/catalog/crops/{crops['olive']}/varieties", headers=owner).json()
    tree = {
        "variety_id": varieties[0]["id"],
        "planting_year": 2019,
        "density_input": "spacing",
        "row_spacing_m": "4",
        "tree_spacing_m": "2",
    }
    sown = {"sowing_date": "2025-11-15", "seeding_rate_kg_ha": "150", "variety_text": "Vitron"}
    for old, new, planting, kept in (
        ("olive", "tomato", tree, {"planting_year": 2019}),
        ("wheat", "alfalfa", sown, {"planting_year": 2025, "sowing_date": "2025-11-15"}),
        ("wheat", "tomato", sown, {"planting_year": 2025}),
        # No crop before: the typed tree fields are this crop's.
        (None, "olive", tree, {"row_spacing_m": "4.00", "planting_year": 2019}),
    ):
        block = _block(client, farm, owner, old, f"{old} to {new}")
        saved = _put(client, owner, block, planting).json()
        moved = client.patch(
            f"/v1/blocks/{block['id']}",
            headers={**owner, "If-Match": str(saved["version"])},
            json={"crop_id": crops[new]},
        )
        assert moved.status_code == 200, moved.text
        row = moved.json()["plantings"][0]
        fields = ("variety_id", "variety_text", "seeding_rate_kg_ha", "row_spacing_m")
        for field in (*fields, "sowing_date", "planting_year"):
            if old is None and field == "variety_id":
                assert row[field] == tree["variety_id"]
                continue
            assert row[field] == kept.get(field), (old, new, field)
        if old == "wheat":
            history = client.get(f"/v1/blocks/{block['id']}/history", headers=owner).json()
            assert history[0]["diff"]["planting.0.seeding_rate_kg_ha"] == ["150.00", None]


def test_farm_pages_work_with_crops_without_stages(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    """Crops added with names only have no stages: every page still answers."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _alfalfa(client, farm, owner)
    farm_path, path = f"/v1/farms/{farm.id}", f"/v1/blocks/{block['id']}"
    crop = {"crop_id": block["crop"]["id"]}
    for url, params in (
        (f"{farm_path}/stages/summary", {**crop, "year": 2026}),
        (f"{farm_path}/stage-dd", crop),
        (f"{farm_path}/stage-prefs", crop),
        (f"{farm_path}/scores", {}),
        (f"{farm_path}/timeline", {}),
        (f"{farm_path}/week-review", {}),
        (f"{path}/season-review", {"season_year": 2026}),
    ):
        response = client.get(url, headers=owner, params=params)
        assert response.status_code == 200, (url, response.text)


def test_sown_block_needs_its_year_not_a_density(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, "wheat")
    path = f"/v1/blocks/{block['id']}/complete"

    def gaps(version: int) -> dict[str, str]:
        response = client.post(path, headers={**owner, "If-Match": str(version)})
        assert response.status_code == 422
        return response.json()["fields"]

    assert gaps(block["version"])["planting"] == "planting.year_required"
    sown = _put(client, owner, block, {"sowing_date": "2025-11-15"}).json()
    assert "planting" not in gaps(sown["version"])


def test_new_fields_need_a_crop_first(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _block(client, farm, owner, None)
    refused = _put(client, owner, block, {"sowing_date": "2025-11-15"})
    assert refused.json()["fields"] == {"plantings.0.sowing_date": "planting.crop_required"}


# --- cuts log ---


def _alfalfa(client: TestClient, farm, owner: dict[str, str], name: str = "Alfalfa") -> dict:
    block = _block(client, farm, owner, "alfalfa", name)
    saved = _put(client, owner, block, {"forage_cycle": "perennial", "establishment_year": 2024})
    assert saved.status_code == 200, saved.text
    assert saved.json()["plantings"][0]["planting_year"] == 2024
    return saved.json()


def test_cuts_log_with_done_by_versions_and_history(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _alfalfa(client, farm, owner)
    ali = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Ali", "role": "operator", "kind": "permanent"},
    ).json()
    path = f"/v1/blocks/{block['id']}/forage-cuts"
    first = client.post(
        path,
        headers=owner,
        json={"date": "2026-05-02", "notes": " First cut ", "done_by_worker_id": ali["id"]},
    )
    assert first.status_code == 201, first.text
    cut = first.json()
    assert cut["notes"] == "First cut"
    assert cut["done_by"]["name"] == "Ali" and cut["done_by"]["differs"] is True
    client.post(path, headers=owner, json={"date": "2026-06-10"})
    listed = client.get(path, headers=owner).json()["cuts"]
    assert [row["date"] for row in listed] == ["2026-06-10", "2026-05-02"]

    # Replacing the planting keeps the log.
    _put(client, owner, block, {"forage_cycle": "perennial", "establishment_year": 2023})
    assert len(client.get(path, headers=owner).json()["cuts"]) == 2

    one = f"{path}/{cut['id']}"
    body = {"date": "2026-05-03", "notes": "First cut"}
    assert client.put(one, headers=owner, json=body).status_code == 428
    assert client.put(one, headers={**owner, "If-Match": "9"}, json=body).status_code == 409
    edited = client.put(one, headers={**owner, "If-Match": "1"}, json=body)
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2 and edited.json()["done_by"]["name"] == "Ali"
    assert client.delete(one, headers=owner).status_code == 428
    assert client.delete(one, headers={**owner, "If-Match": "2"}).status_code == 204
    assert client.put(one, headers={**owner, "If-Match": "2"}, json=body).status_code == 404
    with SessionLocal() as session:
        history = session.scalars(
            select(RecordVersion)
            .where(RecordVersion.entity_id == uuid.UUID(cut["id"]))
            .order_by(RecordVersion.version)
        ).all()
    assert [row.version for row in history] == [2, 3]
    assert history[0].diff == {"date": ["2026-05-02", "2026-05-03"]}
    assert history[1].diff["date"] == ["2026-05-03", None]
    assert history[1].diff["done_by_worker_id"] == [ali["id"], None]

    unknown = client.post(
        path,
        headers=owner,
        json={"date": "2026-05-02", "done_by_worker_id": str(uuid.uuid4())},
    )
    assert unknown.json()["fields"] == {"done_by_worker_id": "done_by.unknown"}
    later = (datetime.now(UTC) + timedelta(days=3)).date().isoformat()
    future = client.post(path, headers=owner, json={"date": later})
    assert future.json()["fields"] == {"date": "forage_cut.date_in_future"}


def test_cuts_only_on_perennial_forage(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    annual = _block(client, farm, owner, "silage_maize", "Maize")
    _put(client, owner, annual, {"forage_cycle": "annual"})
    wheat = _block(client, farm, owner, "wheat", "Wheat")
    for block in (annual, wheat):
        refused = client.post(
            f"/v1/blocks/{block['id']}/forage-cuts", headers=owner, json={"date": "2026-05-02"}
        )
        assert refused.status_code == 422
        assert refused.json()["code"] == "forage_cut.not_perennial_forage"
    year = _put(client, owner, annual, {"forage_cycle": "annual", "establishment_year": 2024})
    assert year.json()["fields"] == {"plantings.0.establishment_year": "planting.needs_perennial"}


def test_cuts_access(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block = _alfalfa(client, farm, owner)
    other = _alfalfa(client, farm, owner, "Other alfalfa")
    path = f"/v1/blocks/{block['id']}/forage-cuts"
    body = {"date": "2026-05-02"}
    cut = client.post(path, headers=owner, json=body).json()

    stranger = auth_header(make_user("stranger@agrect.app", "stranger-password"))
    assert client.get(path, headers=stranger).status_code == 404
    assert client.post(path, headers=stranger, json=body).status_code == 404
    # A cut is only reachable through its own block.
    crossed = f"/v1/blocks/{other['id']}/forage-cuts/{cut['id']}"
    assert client.delete(crossed, headers={**owner, "If-Match": "1"}).status_code == 404

    no_part = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    assert client.get(path, headers=no_part).status_code == 403
    viewer = _join(
        client, _invite(client, farm, owner, email="v@example.com", parts=["growth_harvest"])
    )
    assert client.get(path, headers=viewer).status_code == 200
    assert client.post(path, headers=viewer, json=body).status_code == 403
    one = f"{path}/{cut['id']}"
    assert client.put(one, headers={**viewer, "If-Match": "1"}, json=body).status_code == 403
    assert client.delete(one, headers={**viewer, "If-Match": "1"}).status_code == 403
