"""Water permits, farm map features, certificate files and the audit pack (D-117 to D-120)."""

import io
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_blocks_geo import rectangle
from tests.test_operations_api import _ops_block, _owner, _valve_ids
from tests.test_timeline_api import _irrigate

PDF = b"%PDF-1.4\n%test\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def media_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "capture_max_bytes", 4096)
    return tmp_path


def test_water_permit_uses_logged_irrigation(
    client: TestClient,
    db: Session,
    media_dir: Path,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, user = _owner(make_user, make_farm, auth_header, "permit@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    source = client.post(
        f"/v1/farms/{farm.id}/water-sources", headers=headers, json={"name": "Well", "kind": "well"}
    )
    assert source.status_code == 201, source.text
    source_id = source.json()["id"]
    base = f"/v1/farms/{farm.id}/compliance/water-sources"

    listed = client.get(base, headers=headers).json()
    row = listed["sources"][0]
    assert row["kind"] == "well" and row["version"] == 0 and row["used_m3"] is None

    client.post(
        f"/v1/farms/{farm.id}/station/pumps",
        headers=headers,
        json={"name": "P1", "flow_m3h": "20", "water_source_id": source_id},
    )
    valve, _ = _valve_ids(db, block_id)
    today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
    _irrigate(db, farm, user, block_id, valve, today)  # 10 m³
    db.commit()

    path = f"{base}/{source_id}/permit"
    assert client.patch(path, headers=headers, json={"allowed_m3": "100"}).status_code == 428
    saved = client.patch(
        path,
        headers={**headers, "If-Match": "0"},
        json={
            "permit_needed": "yes",
            "allowed_m3": "100",
            "allowed_per": "year",
            "permit_expires_on": str(today + timedelta(days=30)),
        },
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert Decimal(body["used_m3"]) == Decimal(10)
    assert Decimal(body["left_m3"]) == Decimal(90)
    assert body["expires_in_days"] == 30
    assert body["blocks"] and body["version"] == 1

    filed = client.put(
        f"{path}/file",
        headers={**headers, "If-Match": "1"},
        files={"file": ("permit.pdf", PDF, "application/pdf")},
    )
    assert filed.status_code == 200, filed.text
    assert filed.json()["has_file"] is True
    got = client.get(f"{path}/file", headers=headers)
    assert got.status_code == 200 and got.content == PDF


def test_features_certificates_and_audit_pack(
    client: TestClient,
    media_dir: Path,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "features@agrect.app")
    _ops_block(client, farm, headers)
    base = f"/v1/farms/{farm.id}/compliance/features"

    bad = client.post(base, headers=headers, json={"kind": "castle", "geometry": {"type": "Point"}})
    assert bad.json()["fields"] == {
        "kind": "feature.kind_required",
        "geometry": "feature.geometry_invalid",
    }
    point = client.post(
        base,
        headers=headers,
        json={
            "kind": "chemical_store",
            "name": "Store",
            "geometry": {"type": "Point", "coordinates": [3.0, 36.0]},
        },
    )
    assert point.status_code == 201, point.text
    assert point.json()["area_ha"] is None
    area = client.post(
        base,
        headers=headers,
        json={"kind": "buffer_zone", "geometry": rectangle(36.0, 3.0, 50, 40)},
    )
    assert abs(Decimal(area.json()["area_ha"]) - Decimal("0.2")) < Decimal("0.001")
    listed = client.get(base, headers=headers).json()
    assert listed["counts"]["chemical_store"] == 1 and listed["counts"]["fuel_tank"] == 0
    photo = client.put(
        f"{base}/{point.json()['id']}/file",
        headers={**headers, "If-Match": "1"},
        files={"file": ("store.png", PNG, "image/png")},
    )
    assert photo.status_code == 200, photo.text

    worker = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=headers,
        json={"name": "Amine", "role": "operator", "kind": "seasonal"},
    )
    assert worker.status_code == 201, worker.text
    qual = client.post(
        f"/v1/farms/{farm.id}/people/{worker.json()['id']}/qualifications",
        headers=headers,
        json={"kind": "first_aid", "obtained_on": "2025-01-10"},
    ).json()
    cert = client.put(
        f"/v1/farms/{farm.id}/qualifications/{qual['id']}/file",
        headers={**headers, "If-Match": "1"},
        files={"file": ("cert.pdf", PDF, "application/pdf")},
    )
    assert cert.status_code == 200, cert.text
    assert cert.json()["has_file"] is True and cert.json()["version"] == 2
    wrong = client.put(
        f"/v1/farms/{farm.id}/qualifications/{qual['id']}/file",
        headers={**headers, "If-Match": "2"},
        files={"file": ("cert.txt", b"hello", "text/plain")},
    )
    assert wrong.json()["fields"]["file"] == "compliance.file_type"

    season = datetime.now(UTC).year
    pack = client.get(f"/v1/farms/{farm.id}/compliance/audit-pack?season={season}", headers=headers)
    assert pack.status_code == 200, pack.text
    readiness = pack.json()["readiness"]
    assert readiness["files"] == 2
    assert pack.json()["qualifications"][0]["has_file"] is True
    assert (
        client.get(
            f"/v1/farms/{farm.id}/compliance/audit-pack?season=1990", headers=headers
        ).status_code
        == 422
    )
    archive = client.get(
        f"/v1/farms/{farm.id}/compliance/audit-pack/attachments.zip?season={season}",
        headers=headers,
    )
    assert archive.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(archive.content)).namelist()
    assert "contents.csv" in names
    assert any(n.startswith("certificates/") and n.endswith(".pdf") for n in names)
    assert any(n.startswith("farm-map/") and n.endswith(".png") for n in names)

    _o, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-feat@agrect.app")
    assert client.get(base, headers=other_headers).status_code in (403, 404)
