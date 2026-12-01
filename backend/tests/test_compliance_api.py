"""Compliance registers: PDF upload, due/overdue/failed counts, file type check, scoping."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.modules.auth.models import AppUser
from app.modules.compliance.files import sniff
from app.modules.farms.models import Farm
from tests.test_operations_api import _ops_block, _owner

ZONE = ZoneInfo("Africa/Algiers")
PDF = b"%PDF-1.4\n%test\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


@pytest.fixture
def media_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "capture_max_bytes", 4096)
    return tmp_path


def test_sniff() -> None:
    assert sniff(PDF) is not None and sniff(PDF).mime == "application/pdf"
    assert sniff(b"\x89PNG\r\n\x1a\n....") is not None
    assert sniff(b"hello") is None


def test_compliance_records(
    client: TestClient,
    media_dir: Path,
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    farm, headers, _user = _owner(make_user, make_farm, auth_header, "compliance@agrect.app")
    block_id = str(_ops_block(client, farm, headers)["id"])
    today = datetime.now(UTC).astimezone(ZONE).date()
    base = f"/v1/farms/{farm.id}/compliance/records"

    doc = client.post(
        base,
        headers=headers,
        data={
            "record_type": "document",
            "kind": "risk_assessment",
            "title": "Site risk assessment",
            "version_label": "v2",
            "due_on": str(today + timedelta(days=10)),
        },
        files={"file": ("risk.pdf", PDF, "application/pdf")},
    )
    assert doc.status_code == 201, doc.text
    body = doc.json()
    assert body["has_file"] is True
    assert body["due_soon"] is True
    stored = list(media_dir.rglob("*.pdf"))
    assert len(stored) == 1 and stored[0].read_bytes() == PDF
    file_resp = client.get(f"{base}/{body['id']}/file", headers=headers)
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"

    wrong = client.post(
        base,
        headers=headers,
        data={"record_type": "document", "kind": "plan", "title": "x"},
        files={"file": ("x.pdf", b"not a pdf", "application/pdf")},
    )
    assert wrong.json()["fields"]["file"] == "compliance.file_type"
    no_kind = client.post(
        base, headers=headers, data={"record_type": "lab_analysis", "title": "Soil"}
    )
    assert no_kind.json()["fields"]["kind"] == "compliance.kind_required"

    client.post(
        base,
        headers=headers,
        data={
            "record_type": "lab_analysis",
            "kind": "water",
            "title": "Well water",
            "provider": "Lab Sétif",
            "block_id": block_id,
            "record_date": str(today - timedelta(days=5)),
        },
    )
    check = client.post(
        base,
        headers=headers,
        data={
            "record_type": "equipment_check",
            "kind": "sprayer_calibration",
            "title": "Atomiser calibration",
            "result": "fail",
            "due_on": str(today - timedelta(days=1)),
        },
    ).json()
    assert check["overdue"] is True

    docs = client.get(f"{base}?type=document", headers=headers).json()
    assert docs["summary"]["count"] == 1 and docs["summary"]["due_30d"] == 1
    labs = client.get(f"{base}?type=lab_analysis", headers=headers).json()
    assert labs["records"][0]["block_name"] == "North"
    checks = client.get(f"{base}?type=equipment_check", headers=headers).json()
    assert checks["summary"] == {
        "count": 1,
        "due_30d": 0,
        "overdue": 1,
        "failed": 1,
        "source": "calculated",
    }

    path = f"{base}/{check['id']}"
    passed = client.patch(path, headers={**headers, "If-Match": "1"}, json={"result": "pass"})
    assert passed.json()["result"] == "pass"
    assert (
        client.patch(path, headers={**headers, "If-Match": "1"}, json={"notes": "x"}).status_code
        == 409
    )

    _other, other_headers, _ = _owner(make_user, make_farm, auth_header, "other-comp@agrect.app")
    assert client.get(f"{base}?type=document", headers=other_headers).status_code == 404
    assert client.get(f"{base}/{body['id']}/file", headers=other_headers).status_code == 404
    assert (
        client.delete(f"{base}/{body['id']}", headers={**headers, "If-Match": "1"}).status_code
        == 204
    )
    assert list(media_dir.rglob("*.pdf")) == []
