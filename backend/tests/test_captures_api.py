"""Quick capture: photo, voice and text notes, file checks, review, delete, journal."""

import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from tests.test_operations_api import _ops_block, _owner

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x01" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x02" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x03" * 64
HEIC = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00" + b"\x04" * 64
WEBM = b"\x1a\x45\xdf\xa3" + b"\x05" * 64
OGG = b"OggS\x00\x02" + b"\x06" * 64
M4A = b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00" + b"\x07" * 64
MP3 = b"ID3\x04\x00" + b"\x08" * 64
MP3_FRAME = b"\xff\xfb\x90\x64" + b"\x09" * 64
# Tests use a small size limit (CAPTURE_MAX_BYTES), never a 10 MB upload.
SMALL_LIMIT = 4096


@pytest.fixture
def media_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "capture_max_bytes", SMALL_LIMIT)
    return tmp_path


def _stored_files(media: Path) -> list[Path]:
    return sorted(path for path in media.rglob("*") if path.is_file())


def _post(
    client: TestClient,
    farm: Farm,
    headers: dict[str, str],
    *,
    file: tuple[str, bytes, str] | None = None,
    **fields: str,
):
    files = None if file is None else {"file": file}
    return client.post(f"/v1/farms/{farm.id}/captures", headers=headers, data=fields, files=files)


def _photo(client: TestClient, farm: Farm, headers: dict[str, str], **fields: str):
    return _post(
        client,
        farm,
        headers,
        file=("leaf.jpg", JPEG, "image/jpeg"),
        kind="photo",
        category="pests_disease",
        **fields,
    )


Owner = tuple[Farm, dict[str, str], AppUser]


@pytest.fixture
def owner(
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> Owner:
    return _owner(make_user, make_farm, auth_header, "capture-owner@agrect.app")


@pytest.fixture
def stranger(
    make_user: Callable[[str, str], AppUser],
    make_farm: Callable[..., Farm],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> Owner:
    return _owner(make_user, make_farm, auth_header, "capture-stranger@agrect.app")


@pytest.mark.parametrize(
    ("kind", "content", "declared", "mime", "extension"),
    [
        ("photo", JPEG, "image/jpeg", "image/jpeg", ".jpg"),
        ("photo", PNG, "image/png", "image/png", ".png"),
        ("photo", WEBP, "image/webp", "image/webp", ".webp"),
        ("photo", HEIC, "image/heic", "image/heic", ".heic"),
        ("voice", WEBM, "audio/webm;codecs=opus", "audio/webm", ".webm"),
        ("voice", OGG, "audio/ogg", "audio/ogg", ".ogg"),
        ("voice", M4A, "audio/mp4", "audio/mp4", ".m4a"),
        ("voice", M4A, "audio/x-m4a", "audio/mp4", ".m4a"),
        ("voice", MP3, "audio/mpeg", "audio/mpeg", ".mp3"),
        ("voice", MP3_FRAME, "audio/mpeg", "audio/mpeg", ".mp3"),
    ],
)
def test_upload_photo_and_voice_start_pending(
    client: TestClient,
    media_dir: Path,
    owner: Owner,
    kind: str,
    content: bytes,
    declared: str,
    mime: str,
    extension: str,
) -> None:
    farm, headers, user = owner
    block_id = str(_ops_block(client, farm, headers)["id"])
    response = _post(
        client,
        farm,
        headers,
        file=("../../etc/passwd name", content, declared),
        kind=kind,
        category="crop",
        block_id=block_id,
        row="R12",
        position="tree 4",
        caption="  Leaf spots  ",
    )
    assert response.status_code == 201, response.text
    assert response.headers["ETag"] == "1"
    body = response.json()
    assert body["kind"] == kind
    assert body["category"] == "crop"
    assert body["block_id"] == block_id
    assert (body["row"], body["position"], body["caption"]) == ("R12", "tree 4", "Leaf spots")
    assert body["review_status"] == "pending"
    assert body["reviewed_at"] is None and body["reviewed_by"] is None
    assert body["has_file"] is True
    assert body["mime"] == mime
    assert body["bytes"] == len(content)
    assert body["sha256"] == hashlib.sha256(content).hexdigest()
    assert body["created_by"] == str(user.id)
    assert "file_path" not in body

    stored = _stored_files(media_dir)
    assert len(stored) == 1
    # Server-generated name under a folder per farm; the client's name is never used.
    assert stored[0].parent == media_dir / str(farm.id)
    assert stored[0].suffix == extension
    assert "passwd" not in str(stored[0])
    assert stored[0].read_bytes() == content


def test_text_note_starts_reviewed(client: TestClient, media_dir: Path, owner: Owner) -> None:
    farm, headers, user = owner
    response = _post(client, farm, headers, kind="text", category="irrigation", caption="Leak V3")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["review_status"] == "reviewed"
    assert body["reviewed_by"] == str(user.id)
    assert body["reviewed_at"] is not None
    assert body["has_file"] is False
    assert body["block_id"] is None
    assert body["mime"] is None and body["bytes"] is None and body["sha256"] is None
    assert _stored_files(media_dir) == []


def test_field_errors(client: TestClient, media_dir: Path, owner: Owner, stranger: Owner) -> None:
    farm, headers, _user = owner
    missing = _post(client, farm, headers, file=("a.jpg", JPEG, "image/jpeg"), kind="photo")
    assert missing.status_code == 422
    assert missing.json()["fields"] == {"category": "capture.category_required"}

    unknown = _post(client, farm, headers, kind="photo", category="soil", caption="x")
    assert unknown.status_code == 422
    assert unknown.json()["fields"] == {
        "category": "capture.category_required",
        "file": "capture.file_required",
    }

    no_text = _post(client, farm, headers, kind="text", category="crop", caption="   ")
    assert no_text.json()["fields"] == {"caption": "capture.text_required"}

    no_kind = _post(client, farm, headers, category="crop", caption="x")
    assert no_kind.json()["fields"] == {"kind": "capture.kind_required"}

    empty = _post(
        client, farm, headers, file=("a.jpg", b"", "image/jpeg"), kind="photo", category="crop"
    )
    assert empty.status_code == 422
    assert empty.json()["fields"] == {"file": "capture.file_required"}

    text_with_file = _post(
        client,
        farm,
        headers,
        file=("a.jpg", JPEG, "image/jpeg"),
        kind="text",
        category="crop",
        caption="x",
    )
    assert text_with_file.json()["fields"] == {"file": "capture.file_type"}

    other_farm, other_headers, _other = stranger
    their_block = str(_ops_block(client, other_farm, other_headers, name="Theirs")["id"])
    foreign = _photo(client, farm, headers, block_id=their_block)
    assert foreign.status_code == 404
    assert foreign.json()["code"] == "block.not_found"
    assert _stored_files(media_dir) == []


@pytest.mark.parametrize(
    ("kind", "content", "declared"),
    [
        ("photo", b"GIF89a" + b"\x00" * 64, "image/jpeg"),  # not an accepted format
        ("photo", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/png"),
        ("photo", PNG, "image/jpeg"),  # bytes say png, declared jpeg
        ("photo", JPEG, "image/gif"),  # a specific type that contradicts the bytes
        ("photo", WEBM, "image/jpeg"),  # a voice file sent as a photo
        ("voice", JPEG, "audio/webm"),  # a photo sent as a voice note
        ("voice", b"\x00\x00\x00\x18ftypavif" + b"\x00" * 64, "audio/mp4"),
        ("voice", b"MZ\x90\x00" + b"\x00" * 64, "audio/mpeg"),
    ],
)
def test_wrong_magic_bytes_rejected(
    client: TestClient,
    media_dir: Path,
    owner: Owner,
    kind: str,
    content: bytes,
    declared: str,
) -> None:
    farm, headers, _user = owner
    response = _post(
        client, farm, headers, file=("x", content, declared), kind=kind, category="crop"
    )
    assert response.status_code == 422, response.text
    assert response.json()["fields"] == {"file": "capture.file_type"}
    assert _stored_files(media_dir) == []


def test_size_limit(client: TestClient, media_dir: Path, owner: Owner) -> None:
    farm, headers, _user = owner
    at_limit = JPEG + b"\x00" * (SMALL_LIMIT - len(JPEG))
    ok = _post(
        client, farm, headers, file=("a.jpg", at_limit, "image/jpeg"), kind="photo", category="crop"
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["bytes"] == SMALL_LIMIT

    over = _post(
        client,
        farm,
        headers,
        file=("b.jpg", at_limit + b"\x00", "image/jpeg"),
        kind="photo",
        category="crop",
    )
    assert over.status_code == 422
    assert over.json()["fields"] == {"file": "capture.file_too_large"}
    # Only the accepted file is on disk: no partial file is left behind.
    assert len(_stored_files(media_dir)) == 1


@pytest.mark.parametrize(
    ("kind", "content", "mime"),
    [
        ("photo", HEIC, "image/heic"),
        ("photo", PNG, "image/png"),
        ("voice", M4A, "audio/mp4"),
        ("voice", OGG, "audio/ogg"),
    ],
)
@pytest.mark.parametrize("declared", ["", "application/octet-stream", None])
def test_unspecific_declared_type_uses_the_magic_bytes(
    client: TestClient,
    media_dir: Path,
    owner: Owner,
    kind: str,
    content: bytes,
    mime: str,
    declared: str | None,
) -> None:
    farm, headers, _user = owner
    upload = ("note", content) if declared is None else ("note", content, declared)
    response = client.post(
        f"/v1/farms/{farm.id}/captures",
        headers=headers,
        data={"kind": kind, "category": "crop"},
        files={"file": upload},
    )
    assert response.status_code == 201, response.text
    assert response.json()["mime"] == mime
    stored = _stored_files(media_dir)
    assert len(stored) == 1 and stored[0].read_bytes() == content


def test_mismatched_declared_type_rejected(
    client: TestClient, media_dir: Path, owner: Owner
) -> None:
    farm, headers, _user = owner
    for declared in ("image/png", "audio/webm", "text/plain"):
        response = _post(
            client, farm, headers, file=("a.jpg", JPEG, declared), kind="photo", category="crop"
        )
        assert response.status_code == 422, declared
        assert response.json()["fields"] == {"file": "capture.file_type"}
    assert _stored_files(media_dir) == []


def test_file_streamed_only_to_the_owner(
    client: TestClient, media_dir: Path, owner: Owner, stranger: Owner
) -> None:
    farm, headers, _user = owner
    capture_id = _photo(client, farm, headers).json()["id"]
    url = f"/v1/farms/{farm.id}/captures/{capture_id}/file"

    served = client.get(url, headers=headers)
    assert served.status_code == 200
    assert served.content == JPEG
    assert served.headers["content-type"] == "image/jpeg"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert "private" in served.headers["cache-control"]
    assert served.headers["content-disposition"].startswith("inline")
    assert capture_id in served.headers["content-disposition"]

    assert client.get(url).status_code == 401

    other_farm, other_headers, _other = stranger
    assert client.get(url, headers=other_headers).status_code == 404
    through_own_farm = client.get(
        f"/v1/farms/{other_farm.id}/captures/{capture_id}/file", headers=other_headers
    )
    assert through_own_farm.status_code == 404
    assert through_own_farm.json()["code"] == "capture.not_found"
    listed = client.get(f"/v1/farms/{other_farm.id}/captures", headers=other_headers)
    assert listed.json()["captures"] == []

    text = _post(client, farm, headers, kind="text", category="crop", caption="Note").json()
    no_file = client.get(f"/v1/farms/{farm.id}/captures/{text['id']}/file", headers=headers)
    assert no_file.status_code == 404
    assert no_file.json()["code"] == "capture.file_not_found"


def test_review_flow_with_if_match(
    client: TestClient, media_dir: Path, owner: Owner, stranger: Owner
) -> None:
    farm, headers, user = owner
    block_id = str(_ops_block(client, farm, headers)["id"])
    photo = _photo(client, farm, headers).json()
    voice = _post(
        client,
        farm,
        headers,
        file=("v.webm", WEBM, "audio/webm"),
        kind="voice",
        category="equipment",
    ).json()
    _post(client, farm, headers, kind="text", category="weather", caption="Hail")
    base = f"/v1/farms/{farm.id}/captures"

    pending = client.get(base, headers=headers, params={"review_status": "pending"}).json()
    assert {row["id"] for row in pending["captures"]} == {photo["id"], voice["id"]}
    by_category = client.get(base, headers=headers, params={"category": "equipment"}).json()
    assert [row["id"] for row in by_category["captures"]] == [voice["id"]]

    url = f"{base}/{photo['id']}"
    change = {
        "review_status": "reviewed",
        "caption": "Powdery mildew",
        "category": "crop",
        "block_id": block_id,
        "row": "R3",
        "position": "north end",
    }
    assert client.patch(url, headers=headers, json=change).status_code == 428
    stale = client.patch(url, headers={**headers, "If-Match": "7"}, json=change)
    assert stale.status_code == 409
    assert stale.json()["code"] == "conflict.version"

    reviewed = client.patch(url, headers={**headers, "If-Match": "1"}, json=change)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.headers["ETag"] == "2"
    body = reviewed.json()
    assert body["review_status"] == "reviewed"
    assert body["reviewed_by"] == str(user.id)
    assert body["reviewed_at"] is not None
    assert (body["caption"], body["category"], body["block_id"]) == (
        "Powdery mildew",
        "crop",
        block_id,
    )
    assert (body["row"], body["position"], body["version"]) == ("R3", "north end", 2)

    in_block = client.get(base, headers=headers, params={"block_id": block_id}).json()
    assert [row["id"] for row in in_block["captures"]] == [photo["id"]]
    pending = client.get(base, headers=headers, params={"review_status": "pending"}).json()
    assert [row["id"] for row in pending["captures"]] == [voice["id"]]

    cleared = client.patch(
        url, headers={**headers, "If-Match": "2"}, json={"block_id": None, "row": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["block_id"] is None and cleared.json()["row"] is None
    assert cleared.json()["review_status"] == "reviewed"

    no_category = client.patch(url, headers={**headers, "If-Match": "3"}, json={"category": None})
    assert no_category.json()["fields"] == {"category": "capture.category_required"}

    text_id = next(
        row["id"]
        for row in client.get(base, headers=headers).json()["captures"]
        if row["kind"] == "text"
    )
    emptied = client.patch(
        f"{base}/{text_id}", headers={**headers, "If-Match": "1"}, json={"caption": " "}
    )
    assert emptied.json()["fields"] == {"caption": "capture.text_required"}

    other_farm, other_headers, _other = stranger
    their_block = str(_ops_block(client, other_farm, other_headers, name="Theirs")["id"])
    foreign = client.patch(
        url, headers={**headers, "If-Match": "3"}, json={"block_id": their_block}
    )
    assert foreign.status_code == 404
    hidden = client.patch(
        f"/v1/farms/{other_farm.id}/captures/{photo['id']}",
        headers={**other_headers, "If-Match": "3"},
        json={"review_status": "reviewed"},
    )
    assert hidden.status_code == 404


def test_delete_removes_the_file(
    client: TestClient, media_dir: Path, owner: Owner, stranger: Owner
) -> None:
    farm, headers, _user = owner
    capture_id = _photo(client, farm, headers).json()["id"]
    url = f"/v1/farms/{farm.id}/captures/{capture_id}"
    assert len(_stored_files(media_dir)) == 1

    assert client.delete(url, headers=headers).status_code == 428
    other_farm, other_headers, _other = stranger
    hidden = client.delete(
        f"/v1/farms/{other_farm.id}/captures/{capture_id}",
        headers={**other_headers, "If-Match": "1"},
    )
    assert hidden.status_code == 404
    assert len(_stored_files(media_dir)) == 1

    deleted = client.delete(url, headers={**headers, "If-Match": "1"})
    assert deleted.status_code == 204
    assert _stored_files(media_dir) == []
    assert client.get(f"{url}/file", headers=headers).status_code == 404
    assert client.get(f"/v1/farms/{farm.id}/captures", headers=headers).json()["captures"] == []


def test_journal_lists_captures(client: TestClient, media_dir: Path, owner: Owner) -> None:
    farm, headers, _user = owner
    block_id = str(_ops_block(client, farm, headers)["id"])
    photo = _photo(client, farm, headers, block_id=block_id, row="R1", caption="Spots").json()
    text = _post(
        client,
        farm,
        headers,
        kind="text",
        category="labour",
        caption="Crew late",
        block_id=block_id,
    ).json()
    _post(client, farm, headers, kind="text", category="crop", caption="No block")

    journal = client.get(f"/v1/blocks/{block_id}/journal", headers=headers)
    assert journal.status_code == 200, journal.text
    items = {item["link_id"]: item for item in journal.json()["items"]}
    assert set(items) == {photo["id"], text["id"]}
    photo_item = items[photo["id"]]
    assert photo_item["kind"] == "capture"
    assert photo_item["capture_kind"] == "photo"
    assert photo_item["category"] == "pests_disease"
    assert photo_item["review_status"] == "pending"
    assert photo_item["has_file"] is True
    assert photo_item["source"] == "entered"
    # The capture's own values, so the client never guesses them (T52).
    assert "title" not in photo_item and "details" not in photo_item
    assert photo_item["title_code"] == "capture.title.photo"
    assert photo_item["params"] == {"caption": "Spots", "row": "R1", "position": None}
    assert (photo_item["caption"], photo_item["row"], photo_item["version"]) == ("Spots", "R1", 1)
    assert photo_item["version"] == photo["version"]
    text_item = items[text["id"]]
    assert text_item["title_code"] == "capture.title.text"
    assert text_item["caption"] == "Crew late"
    assert (text_item["capture_kind"], text_item["review_status"], text_item["has_file"]) == (
        "text",
        "reviewed",
        False,
    )

    only_captures = client.get(
        f"/v1/blocks/{block_id}/journal", headers=headers, params={"types": "capture"}
    ).json()
    assert len(only_captures["items"]) == 2
    without = client.get(
        f"/v1/blocks/{block_id}/journal", headers=headers, params={"types": "harvest"}
    ).json()
    assert without["items"] == []


# --- P5b: "Add my location" (D-135) ----------------------------------------------------


def _square(client: TestClient, farm: Farm, headers: dict[str, str], name: str, size: float) -> str:
    """A square block of `size` degrees whose south-west corner is 35.6 N, 4.2 E."""
    west, south = 4.2, 35.6
    ring = [
        [west, south],
        [west + size, south],
        [west + size, south + size],
        [west, south + size],
        [west, south],
    ]
    created = client.post(
        f"/v1/farms/{farm.id}/blocks",
        headers=headers,
        json={"name": name, "outline": {"type": "Polygon", "coordinates": [ring]}},
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _circle(client: TestClient, farm: Farm, headers: dict[str, str]) -> str:
    """A pivot circle of about 400 m around 36.0 N, 3.0 E."""
    created = client.post(
        f"/v1/farms/{farm.id}/blocks",
        headers=headers,
        json={
            "name": "Pivot 1",
            "shape": "circle",
            "center": {"lat": "36.0", "lon": "3.0"},
            "edge": {"lat": "36.0", "lon": "3.004446"},
            "irrigation_kind": "pivot",
        },
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _note(client: TestClient, farm: Farm, headers: dict[str, str], **fields: str):
    return _post(client, farm, headers, kind="text", category="crop", caption="Seen", **fields)


def test_location_finds_the_block(client: TestClient, media_dir: Path, owner: Owner) -> None:
    farm, headers, _ = owner
    square = _square(client, farm, headers, "Square", 0.004)
    pivot = _circle(client, farm, headers)

    inside = _note(client, farm, headers, lat="35.6021234", lon="4.202", accuracy_m="4.26")
    assert inside.status_code == 201, inside.text
    body = inside.json()
    assert body["block_id"] == square
    assert (body["lat"], body["lon"], body["accuracy_m"]) == ("35.602123", "4.202000", "4.3")

    # 300 m east of the pivot's center: in the circle. 45 degrees at its bounding square: not.
    assert _note(client, farm, headers, lat="36.0", lon="3.0033").json()["block_id"] == pivot
    assert _note(client, farm, headers, lat="36.0034", lon="3.0042").json()["block_id"] is None

    outside = _note(client, farm, headers, lat="35.7", lon="4.3").json()
    assert outside["block_id"] is None
    assert (outside["lat"], outside["accuracy_m"]) == ("35.700000", None)

    # The person's own choice stays, wherever the point is.
    chosen = _note(client, farm, headers, lat="35.602", lon="4.202", block_id=pivot).json()
    assert chosen["block_id"] == pivot and chosen["lat"] == "35.602000"

    without = _note(client, farm, headers).json()
    assert (without["block_id"], without["lat"], without["lon"]) == (None, None, None)

    listed = client.get(f"/v1/farms/{farm.id}/captures?block_id={square}", headers=headers)
    assert [(c["lat"], c["accuracy_m"]) for c in listed.json()["captures"]] == [
        ("35.602123", "4.3")
    ]


def test_location_picks_the_smallest_active_block(
    client: TestClient, media_dir: Path, owner: Owner, stranger: Owner
) -> None:
    farm, headers, _ = owner
    other_farm, other_headers, _ = stranger
    _square(client, other_farm, other_headers, "Not ours", 0.001)
    big = _square(client, farm, headers, "Big", 0.004)
    small = _square(client, farm, headers, "Small", 0.002)
    point = {"lat": "35.6005", "lon": "4.2005"}
    assert _note(client, farm, headers, **point).json()["block_id"] == small
    archived = client.post(f"/v1/blocks/{small}/archive", headers={**headers, "If-Match": "1"})
    assert archived.status_code == 200, archived.text
    assert _note(client, farm, headers, **point).json()["block_id"] == big


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"lat": "91", "lon": "4"}, {"lat": "capture.lat_out_of_range"}),
        ({"lat": "35", "lon": "-180.5"}, {"lon": "capture.lon_out_of_range"}),
        (
            {"lat": "NaN", "lon": "x"},
            {"lat": "capture.lat_out_of_range", "lon": "capture.lon_out_of_range"},
        ),
        ({"lat": "35"}, {"lon": "capture.location_incomplete"}),
        ({"accuracy_m": "4"}, {"lat": "capture.location_incomplete"}),
        ({"lat": "35", "lon": "4", "accuracy_m": "-1"}, {"accuracy_m": "capture.accuracy_invalid"}),
    ],
)
def test_location_errors(
    client: TestClient, media_dir: Path, owner: Owner, fields: dict[str, str], error: dict[str, str]
) -> None:
    farm, headers, _ = owner
    refused = _note(client, farm, headers, **fields)
    assert (refused.status_code, refused.json()["fields"]) == (422, error)


def test_location_follows_block_access(
    client: TestClient, media_dir: Path, owner: Owner, stranger: Owner
) -> None:
    """A person with chosen blocks is never told about another block, by match or by place."""
    from tests.test_access_api import _invite, _join

    farm, headers, _ = owner
    hidden = _square(client, farm, headers, "Hidden", 0.002)
    seen = _square(client, farm, headers, "Seen", 0.004)
    invite = _invite(client, farm, headers, all_blocks=False, block_ids=[seen])
    member = _join(client, invite)
    point = {"lat": "35.6005", "lon": "4.2005"}
    assert _note(client, farm, headers, **point).json()["block_id"] == hidden
    assert _note(client, farm, member, **point).json()["block_id"] == seen

    listed = client.get(f"/v1/farms/{farm.id}/captures", headers=member).json()["captures"]
    assert {c["block_id"]: c["lat"] for c in listed} == {hidden: None, seen: "35.600500"}
    assert _note(client, farm, stranger[1], **point).status_code == 404
