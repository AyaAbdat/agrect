"""Block map patches: area from PostGIS, status totals, invalid polygon, If-Match, scoping."""

from collections.abc import Callable
from decimal import Decimal

from fastapi.testclient import TestClient

from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_blocks_geo import rectangle
from tests.test_operations_api import _ops_block, _owner
from tests.vectors import D


def test_weed_patches(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "maps@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    base = f"/v1/blocks/{block_id}/map-patches"

    # 50 m × 40 m = 2000 m² = 0.2 ha (geodesic area, rounded to 4 decimals).
    created = client.post(
        base,
        headers=headers,
        json={"geometry": rectangle(36.0, 3.0, 50, 40), "status": "infested", "notes": "Bindweed"},
    )
    assert created.status_code == 201, created.text
    patch = created.json()
    assert abs(D(patch["area_ha"]) - Decimal("0.2")) < Decimal("0.001")
    assert patch["geometry"]["type"] == "Polygon"
    client.post(
        base,
        headers=headers,
        json={"geometry": rectangle(36.001, 3.0, 20, 20), "status": "controlled"},
    )

    bad = client.post(
        base,
        headers=headers,
        json={"geometry": {"type": "LineString", "coordinates": [[3.0, 36.0], [3.001, 36.0]]}},
    )
    assert bad.status_code == 422
    assert bad.json()["fields"]["geometry"] == "map_patch.polygon_invalid"

    listed = client.get(base, headers=headers).json()
    assert len(listed["patches"]) == 2
    assert abs(D(listed["summary"]["infested_ha"]) - Decimal("0.2")) < Decimal("0.001")
    assert abs(D(listed["summary"]["controlled_ha"]) - Decimal("0.04")) < Decimal("0.001")
    assert D(listed["summary"]["partial_ha"]) == Decimal("0")

    path = f"{base}/{patch['id']}"
    assert (
        client.patch(
            path, headers={**headers, "If-Match": "3"}, json={"status": "partial"}
        ).status_code
        == 409
    )
    moved = client.patch(path, headers={**headers, "If-Match": "1"}, json={"status": "partial"})
    assert moved.json()["status"] == "partial"
    assert moved.json()["version"] == 2

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-maps@agrect.app")
    assert client.get(base, headers=other_headers).status_code == 404
    assert client.delete(path, headers={**headers, "If-Match": "2"}).status_code == 204
