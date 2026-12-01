"""Traps: create in the block, counts per day, summary, alert, If-Match, scoping."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_operations_api import _ops_block, _owner


def test_traps_and_counts(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "pests@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    base = f"/v1/blocks/{block_id}/traps"

    empty = client.post(base, headers=headers, json={"name": " ", "pest": ""})
    assert empty.status_code == 422
    assert empty.json()["fields"] == {"name": "trap.name_required", "pest": "trap.pest_required"}
    half = client.post(base, headers=headers, json={"name": "T1", "pest": "Moth", "lat": "36"})
    assert half.json()["fields"]["lat"] == "trap.location_incomplete"

    created = client.post(
        base, headers=headers, json={"name": "T1", "pest": "Codling moth", "threshold": "5"}
    )
    assert created.status_code == 201, created.text
    trap = created.json()["trap"]
    assert trap["status"] == "no_count"
    assert len(created.json()["days"]) == 14
    trap_id = trap["id"]

    counted = client.post(f"{base}/{trap_id}/counts", headers=headers, json={"count": 3})
    assert counted.status_code == 201, counted.text
    assert counted.json()["trap"]["count_today"] == 3
    assert counted.json()["trap"]["status"] == "below"
    # A second count the same day replaces the first.
    again = client.post(f"{base}/{trap_id}/counts", headers=headers, json={"count": 7})
    assert again.json()["trap"]["count_today"] == 7
    assert again.json()["trap"]["status"] == "above"
    assert len(again.json()["counts"]) == 1

    future = client.post(
        f"{base}/{trap_id}/counts", headers=headers, json={"count": 1, "observed_on": "2999-01-01"}
    )
    assert future.json()["fields"]["observed_on"] == "trap.date_in_future"

    listed = client.get(base, headers=headers).json()
    assert listed["pressure"] == [
        {
            "pest": "Codling moth",
            "traps": 1,
            "traps_above": 1,
            "traps_counted": 1,
            "latest_total": 7,
        }
    ]

    alerts = client.get(f"/v1/farms/{farm.id}/alerts", headers=headers).json()
    items = alerts["alerts"]
    assert any(a["kind"] == "pest_above_threshold" for a in items)

    path = f"{base}/{trap_id}"
    assert client.patch(path, headers=headers, json={"threshold": "10"}).status_code == 428
    raised = client.patch(path, headers={**headers, "If-Match": "1"}, json={"threshold": "10"})
    assert raised.json()["trap"]["status"] == "below"
    assert raised.json()["trap"]["version"] == 2
    alerts = client.get(f"/v1/farms/{farm.id}/alerts", headers=headers).json()
    items = alerts["alerts"]
    assert not any(a["kind"] == "pest_above_threshold" and a["state"] != "resolved" for a in items)

    count_id = raised.json()["counts"][0]["id"]
    assert client.delete(f"{path}/counts/{count_id}", headers=headers).status_code == 204

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-pests@agrect.app")
    assert client.get(base, headers=other_headers).status_code == 404
    assert client.delete(path, headers={**headers, "If-Match": "2"}).status_code == 204
