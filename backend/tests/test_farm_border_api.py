"""Farm border (D-126): points, PostGIS area and perimeter, validation, access."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modules.registry.models import RecordVersion
from tests.test_access_api import OWN, _invite, _join, _setup

# A square of about 200 m x 200 m near 36° N, 3° E (lat, lon).
SQUARE = [
    ("36.000000", "3.000000"),
    ("36.000000", "3.002225"),
    ("36.001800", "3.002225"),
    ("36.001800", "3.000000"),
]


def _points(pairs: list[tuple[str, str]], source: str = "map") -> list[dict[str, object]]:
    return [{"lat": lat, "lon": lon, "source": source, "accuracy_m": None} for lat, lon in pairs]


def _postgis(db: Session, pairs: list[tuple[str, str]]) -> tuple[Decimal, Decimal]:
    ring = ", ".join(f"{lon} {lat}" for lat, lon in [*pairs, pairs[0]])
    row = db.execute(
        text(
            "SELECT ST_Area(CAST(g AS geography)) / 10000 AS area_ha, "
            "ST_Perimeter(CAST(g AS geography)) AS perimeter_m "
            "FROM (SELECT ST_GeomFromText(:wkt, 4326) AS g) AS src"
        ),
        {"wkt": f"POLYGON(({ring}))"},
    ).one()
    return Decimal(str(row.area_ha)), Decimal(str(row.perimeter_m))


def _close(value: object, expected: Decimal) -> bool:
    return abs(Decimal(str(value)) - expected) <= expected * Decimal("0.001")


def test_square_border_area_perimeter_and_edit(
    client: TestClient, db: Session, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    path = f"/v1/farms/{farm.id}/border"
    empty = client.get(path, headers=owner).json()
    assert empty["points"] == [] and empty["area_ha"] is None
    area_ha, perimeter_m = _postgis(db, SQUARE)

    preview = client.post(f"{path}/preview", headers=owner, json={"points": _points(SQUARE)})
    assert preview.status_code == 200, preview.text
    assert _close(preview.json()["area_ha"], area_ha)
    assert _close(preview.json()["perimeter_m"], perimeter_m)
    assert client.get(path, headers=owner).json()["points"] == []

    version = empty["version"]
    saved = client.put(
        path,
        headers={**owner, "If-Match": str(version)},
        json={"points": _points(SQUARE), "reason": "first survey"},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert len(body["points"]) == 4
    assert body["source"] == "calculated"
    assert _close(body["area_ha"], area_ha)
    assert _close(body["perimeter_m"], perimeter_m)
    assert body["updated_by_name"] == "owner@agrect.app"
    assert body["version"] == version + 1

    stale = client.put(
        path, headers={**owner, "If-Match": str(version)}, json={"points": _points(SQUARE)}
    )
    assert stale.status_code == 409

    closed = _points([*SQUARE, SQUARE[0]], source="walk")
    again = client.put(
        path, headers={**owner, "If-Match": str(body["version"])}, json={"points": closed}
    )
    assert again.status_code == 200, again.text
    assert len(again.json()["points"]) == 4
    assert again.json()["points"][0]["source"] == "walk"

    removed = client.delete(path, headers={**owner, "If-Match": str(again.json()["version"])})
    assert removed.status_code == 204
    assert client.get(path, headers=owner).json()["area_ha"] is None

    history = list(
        db.scalars(
            select(RecordVersion)
            .where(RecordVersion.entity_type == "farm_border", RecordVersion.entity_id == farm.id)
            .order_by(RecordVersion.version)
        )
    )
    assert [row.changed_fields[0] for row in history] == [
        "point_count:0->4",
        "point_count:4->4",
        "point_count:4->0",
    ]
    assert history[0].changed_fields[1] == f"area_ha:null->{body['area_ha']}"
    assert history[2].changed_fields[1].endswith("->null")
    assert history[0].reason == "first survey"


def test_invalid_borders_are_refused(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    path = f"/v1/farms/{farm.id}/border"
    version = client.get(path, headers=owner).json()["version"]
    headers = {**owner, "If-Match": str(version)}

    bowtie = [SQUARE[0], SQUARE[2], SQUARE[1], SQUARE[3]]
    crossed = client.put(path, headers=headers, json={"points": _points(bowtie)})
    assert crossed.status_code == 422
    assert crossed.json()["fields"]["points"] == "border.invalid_polygon"
    preview = client.post(f"{path}/preview", headers=owner, json={"points": _points(bowtie)})
    assert preview.json()["fields"]["points"] == "border.invalid_polygon"

    two = client.put(path, headers=headers, json={"points": _points(SQUARE[:2])})
    assert two.status_code == 422
    assert two.json()["fields"]["points"] == "border.too_few_points"

    outside = client.put(
        path, headers=headers, json={"points": _points([("91", "3"), *SQUARE[1:]])}
    )
    assert outside.json()["fields"]["points"] == "border.coordinate_out_of_range"


def test_border_access(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    path = f"/v1/farms/{farm.id}/border"
    viewer = _join(
        client,
        _invite(client, farm, owner, parts=["blocks_maps", "farm_settings"], can_add=False),
    )
    assert client.get(path, headers=viewer).status_code == 200
    version = client.get(path, headers=viewer).json()["version"]
    refused = client.put(
        path, headers={**viewer, "If-Match": str(version)}, json={"points": _points(SQUARE)}
    )
    assert refused.status_code == 403
    assert refused.json()["code"] == "access.denied"
    assert client.delete(path, headers={**viewer, "If-Match": str(version)}).status_code == 403

    # Blocks and maps only: can see the border, cannot change or remove it.
    mapper = _join(
        client,
        _invite(client, farm, owner, email="m@example.com", parts=["blocks_maps"], can_add=True),
    )
    assert client.get(path, headers=mapper).status_code == 200
    mapper_put = client.put(
        path, headers={**mapper, "If-Match": str(version)}, json={"points": _points(SQUARE)}
    )
    assert mapper_put.status_code == 403
    assert client.delete(path, headers={**mapper, "If-Match": str(version)}).status_code == 403
    preview = client.post(f"{path}/preview", headers=mapper, json={"points": _points(SQUARE)})
    assert preview.status_code == 403

    # A person from another farm sees nothing: 404 on read and write.
    _other, stranger = _setup_other(make_user, make_farm, auth_header)
    assert client.get(path, headers=stranger).status_code == 404
    foreign = client.put(
        path, headers={**stranger, "If-Match": str(version)}, json={"points": _points(SQUARE)}
    )
    assert foreign.status_code == 404

    editor = _join(
        client,
        _invite(
            client,
            farm,
            owner,
            email="e@example.com",
            parts=["blocks_maps", "farm_settings"],
            can_add=True,
        ),
    )
    allowed = client.put(
        path, headers={**editor, "If-Match": str(version)}, json={"points": _points(SQUARE)}
    )
    assert allowed.status_code == 200, allowed.text


def _setup_other(make_user, make_farm, auth_header: OWN):
    stranger = make_user("stranger@agrect.app", "stranger-password")
    return make_farm(stranger, "Other farm", "36.1", "3.1"), auth_header(stranger)
