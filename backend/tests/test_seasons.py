"""Seasons by harvest year (D-142): the rules, the per-crop start and how records follow it."""

from collections.abc import Callable
from datetime import date

from fastapi.testclient import TestClient

from app.core.seasons import DEFAULT_START, SeasonStart, bounds, contains, label_of
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_inputs_api import _price, _product, _treatment
from tests.test_operations_api import _ops_block, _owner


def test_label_and_bounds() -> None:
    # Wheat sown in November 2026 is season 2027 (2026-2027) with the default 1 September start.
    assert label_of(date(2026, 11, 15)) == 2027
    assert label_of(date(2026, 8, 31)) == 2026
    assert label_of(date(2026, 9, 1)) == 2027
    assert bounds(2027) == (date(2026, 9, 1), date(2027, 8, 31))
    # A crop whose season starts on 1 January follows the calendar year.
    calendar_year = SeasonStart(1, 1)
    assert label_of(date(2026, 11, 15), calendar_year) == 2026
    assert bounds(2026, calendar_year) == (date(2026, 1, 1), date(2026, 12, 31))
    # 29 February start: 28 February in other years.
    leap = SeasonStart(2, 29)
    assert bounds(2027, leap) == (date(2026, 2, 28), date(2027, 2, 27))
    assert bounds(2029, leap) == (date(2028, 2, 29), date(2029, 2, 27))
    assert contains(2027, date(2026, 12, 31), DEFAULT_START)
    assert not contains(2027, date(2027, 9, 1), DEFAULT_START)


def test_season_starts_set_by_the_farmer(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "seasons@agrect.app")
    block = _ops_block(client, farm, headers)
    crop_id = block["crop"]["id"]
    path = f"/v1/farms/{farm.id}/season-starts"

    read = client.get(path, headers=headers)
    assert read.status_code == 200, read.text
    body = read.json()
    assert body["default"] == {"month": 9, "day": 1}
    row = next(item for item in body["crops"] if item["crop_id"] == crop_id)
    assert (row["month"], row["day"], row["source"], row["on_farm"]) == (9, 1, "default", True)
    assert body["crops"][0]["on_farm"] is True  # crops grown on the farm come first

    # A plan made with the default start covers 1 September – 31 August.
    plan = client.post(
        f"/v1/blocks/{block['id']}/crop-plan",
        headers=headers,
        json={"season_year": 2027, "start": "empty"},
    )
    assert plan.status_code == 201, plan.text
    assert (plan.json()["season_start"], plan.json()["season_end"]) == ("2026-09-01", "2027-08-31")

    saved = client.put(
        path, headers=headers, json={"crops": [{"crop_id": crop_id, "month": 11, "day": 15}]}
    )
    assert saved.status_code == 200, saved.text
    row = next(item for item in saved.json()["crops"] if item["crop_id"] == crop_id)
    assert (row["month"], row["day"], row["source"]) == (11, 15, "entered")

    # A new plan follows the crop's start; the season is still named by the year it ends.
    later = client.post(
        f"/v1/blocks/{block['id']}/crop-plan",
        headers=headers,
        json={"season_year": 2028, "start": "empty"},
    )
    assert later.status_code == 201, later.text
    weeks = later.json()["weeks"]
    assert (later.json()["season_start"], later.json()["season_end"]) == (
        "2027-11-15",
        "2028-11-14",
    )
    assert weeks[0]["week_start"] == "2027-11-14"  # Sunday; its Wednesday is 17 November
    review = client.get(
        f"/v1/blocks/{block['id']}/season-review", headers=headers, params={"season_year": 2028}
    )
    assert review.json()["season_start"] == "2027-11-15"

    bad = client.put(
        path,
        headers=headers,
        json={
            "crops": [
                {"crop_id": crop_id, "month": 2, "day": 30},
                {"crop_id": crop_id, "month": 3, "day": 1},
            ]
        },
    )
    assert bad.status_code == 422
    assert bad.json()["fields"] == {
        "crops.0.day": "season_start.day_invalid",
        "crops.1.crop_id": "season_start.crop_twice",
    }
    unknown = client.put(
        path,
        headers=headers,
        json={"crops": [{"crop_id": "00000000-0000-0000-0000-000000000000", "month": 1, "day": 1}]},
    )
    assert unknown.json()["fields"] == {"crops.0.crop_id": "season_start.crop_unknown"}

    # Leaving the crop out puts it back on the default start.
    cleared = client.put(path, headers=headers, json={"crops": []})
    row = next(item for item in cleared.json()["crops"] if item["crop_id"] == crop_id)
    assert row["source"] == "default"

    other, other_headers, _ = _owner(make_user, make_farm, auth_header, "seasons-o@agrect.app")
    assert client.get(path, headers=other_headers).status_code == 404
    assert other.id != farm.id


def test_costs_follow_each_blocks_season(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "seasons-c@agrect.app")
    block = _ops_block(client, farm, headers)
    product = _product(client, farm, headers)
    _price(
        client,
        farm,
        headers,
        {
            "resource": "product",
            "product_id": product["id"],
            "valid_from": "2020-01-01",
            "dzd_per_unit": "1000",
        },
    )
    _treatment(client, farm, headers, str(block["id"]), str(product["id"]), "1", "2026-10-10")

    def block_total(season: int) -> str:
        found = client.get(
            f"/v1/blocks/{block['id']}/costs", headers=headers, params={"season": season}
        )
        assert found.status_code == 200, found.text
        return found.json()["total_dzd"]

    def farm_total(season: int) -> str:
        return client.get(
            f"/v1/farms/{farm.id}/costs", headers=headers, params={"season": season}
        ).json()["total_dzd"]

    # Default start: 10 October 2026 is season 2027.
    assert float(block_total(2027)) > 0 and float(block_total(2026)) == 0
    assert farm_total(2027) == block_total(2027)
    # The crop's season set to calendar years: the same job is now season 2026.
    client.put(
        f"/v1/farms/{farm.id}/season-starts",
        headers=headers,
        json={"crops": [{"crop_id": block["crop"]["id"], "month": 1, "day": 1}]},
    )
    assert float(block_total(2026)) > 0 and float(block_total(2027)) == 0
    assert farm_total(2026) == block_total(2026)
