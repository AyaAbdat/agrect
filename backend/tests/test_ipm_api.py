"""Block IPM plan: create, products with stock, linked traps, reasoned edits, review, scoping."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_alerts_hardening import _product
from tests.test_operations_api import _ops_block, _owner


def test_ipm_plan(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "ipm@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    base = f"/v1/blocks/{block_id}/ipm"
    product_id = str(_product(client, farm, headers)["id"])

    assert client.post(base, headers=headers, json={"name": " "}).json()["fields"] == {
        "name": "ipm.name_required"
    }
    other_farm, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-ipm@agrect.app")
    foreign = str(_product(client, other_farm, other_headers)["id"])
    bad = client.post(base, headers=headers, json={"name": "Moth", "product_ids": [foreign]})
    assert bad.json()["fields"]["product_ids"] == "ipm.product_unknown"

    client.post(
        f"/v1/blocks/{block_id}/traps",
        headers=headers,
        json={"name": "P1", "pest": "codling moth", "threshold": "5"},
    )
    created = client.post(
        base,
        headers=headers,
        json={
            "name": "Codling moth",
            "trigger": "5 per trap per week",
            "step1": "Mating disruption",
            "product_ids": [product_id, product_id],
            "budget_dzd": "12000",
        },
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    assert [p["product_id"] for p in entry["products"]] == [product_id]
    assert [t["name"] for t in entry["traps"]] == ["P1"]

    path = f"{base}/{entry['id']}"
    no_reason = client.patch(path, headers={**headers, "If-Match": "1"}, json={"step2": "Spray"})
    assert no_reason.json()["fields"]["reason"] == "ipm.reason_required"
    edited = client.patch(
        path,
        headers={**headers, "If-Match": "1"},
        json={"step2": "Spray", "product_ids": [], "reason": "Advisor visit"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["step2"] == "Spray"
    assert edited.json()["products"] == []
    reviewed = client.patch(
        path, headers={**headers, "If-Match": "2"}, json={"reviewed_on": "2026-01-10"}
    )
    assert reviewed.json()["reviewed_on"] == "2026-01-10"

    deviations = client.get(f"{base}/deviations", headers=headers).json()["deviations"]
    assert len(deviations) == 1
    assert sorted(deviations[0]["what_changed"]) == ["product_ids", "step2"]
    assert deviations[0]["reason"] == "Advisor visit"

    assert client.get(base, headers=other_headers).status_code == 404
    assert client.delete(path, headers={**headers, "If-Match": "1"}).status_code == 409
    assert client.delete(path, headers={**headers, "If-Match": "3"}).status_code == 204
    assert client.get(base, headers=headers).json()["entries"] == []
