"""Multi-user access (D-123, D-124): invites, per-person parts, blocks, money, admin."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import mailer
from app.core.access import route_rule
from app.main import app
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.labour.models import WorkerInvite
from tests.test_harvest_api import _harvest_block
from tests.test_inputs_api import _price, _product

PASSWORD = "staff-password-1"
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

OWN = Callable[[AppUser], dict[str, str]]


@pytest.fixture(autouse=True)
def _empty_outbox() -> None:
    mailer.OUTBOX.clear()


def _token(url: str) -> str:
    return url.rsplit("/", 1)[1]


def _invite(
    client: TestClient,
    farm: Farm,
    headers: dict[str, str],
    email: str = "ali@example.com",
    **access: object,
) -> dict:
    body = {
        "first_name": "Ali",
        "last_name": "Benali",
        "email": email,
        "job": "pivot_operator",
        "parts": ["blocks_maps"],
        **access,
    }
    response = client.post(f"/v1/farms/{farm.id}/invites", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _join(client: TestClient, invite: dict) -> dict[str, str]:
    token = _token(invite["invite_url"])
    accepted = client.post(
        f"/v1/invites/{token}/accept",
        json={"first_name": "Ali", "last_name": "Benali", "password": PASSWORD},
    )
    assert accepted.status_code == 200, accepted.text
    return {"Authorization": f"Bearer {accepted.json()['access_token']}"}


def _setup(make_user, make_farm, auth_header) -> tuple[Farm, dict[str, str]]:
    owner = make_user("owner@agrect.app", "owner-password")
    farm = make_farm(owner, "Green Valley", "35.6", "4.2")
    return farm, auth_header(owner)


def _block(client: TestClient, farm: Farm, headers: dict[str, str], name: str) -> str:
    created = client.post(f"/v1/farms/{farm.id}/blocks", headers=headers, json={"name": name})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_every_farm_route_has_an_access_rule() -> None:
    skip = (
        "/v1/health",
        "/v1/auth",
        "/v1/me",
        "/v1/admin",
        "/v1/invites",
        "/v1/catalog",
        "/v1/exports",  # opened by its random token, without an account (D-138)
    )
    missing = []
    for path in app.openapi()["paths"]:
        if path.startswith(skip):
            continue
        if route_rule(path) is None:
            missing.append(path)
    assert missing == []


def test_invite_email_accept_and_member_farm(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    invite = _invite(client, farm, owner)
    assert invite["email_sent"] is False  # no Brevo key in tests: the link is shown instead
    assert invite["person"]["status"] == "invited"
    assert invite["invite_url"].startswith("http")
    assert len(mailer.OUTBOX) == 1
    mail = mailer.OUTBOX[0]
    assert mail.to_email == "ali@example.com"
    assert "Bonjour Ali" in mail.text and invite["invite_url"] in mail.text

    token = _token(invite["invite_url"])
    public = client.get(f"/v1/invites/{token}")
    assert public.status_code == 200
    assert public.json()["farm_name"] == "Green Valley"
    assert public.json()["account_exists"] is False

    short = client.post(
        f"/v1/invites/{token}/accept", json={"first_name": "Ali", "password": "short"}
    )
    assert short.status_code == 422

    staff = _join(client, invite)
    me = client.get("/v1/me", headers=staff).json()
    assert me["role"] == "staff"
    assert me["farms"] == [
        {
            "id": str(farm.id),
            "name": "Green Valley",
            "access": "member",
            "suspended": False,
            "has_logo": False,
        }
    ]
    access = client.get(f"/v1/farms/{farm.id}/access", headers=staff).json()
    assert access["kind"] == "member"
    assert access["parts"] == ["blocks_maps"]
    assert access["money"] == []

    used = client.post(
        f"/v1/invites/{token}/accept", json={"first_name": "A", "password": PASSWORD}
    )
    assert used.status_code == 410

    people = client.get(f"/v1/farms/{farm.id}/people", headers=owner).json()
    assert people["people"][0]["login"] is True
    assert people["people"][0]["worker"]["name"] == "Ali Benali"


def test_parts_view_only_and_owner_only(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    staff = _join(client, _invite(client, farm, owner, parts=["blocks_maps", "team_tasks"]))

    assert client.get(f"/v1/farms/{farm.id}/blocks", headers=staff).status_code == 200
    assert client.get(f"/v1/farms/{farm.id}", headers=staff).status_code == 200
    denied = client.post(f"/v1/farms/{farm.id}/blocks", headers=staff, json={"name": "X"})
    assert denied.status_code == 403
    assert denied.json()["code"] == "access.denied"
    assert client.get(f"/v1/farms/{farm.id}/irrigation-today", headers=staff).status_code == 403
    # Captures go to every member.
    assert client.get(f"/v1/farms/{farm.id}/captures", headers=staff).status_code == 200
    # Inviting and changing access stays with the owner even with team_tasks.
    other = client.post(
        f"/v1/farms/{farm.id}/invites",
        headers=staff,
        json={"first_name": "B", "email": "b@example.com", "job": "worker"},
    )
    assert other.status_code == 403


def test_view_and_add_and_actions(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    adder = _join(client, _invite(client, farm, owner, parts=["blocks_maps"], can_add=True))
    assert (
        client.post(f"/v1/farms/{farm.id}/blocks", headers=adder, json={"name": "A"}).status_code
        == 201
    )

    # "Add missions" lets a person add tasks without the Team part.
    tasker = _join(
        client,
        _invite(client, farm, owner, email="t@example.com", parts=[], actions=["add_missions"]),
    )
    made = client.post(
        f"/v1/farms/{farm.id}/tasks", headers=tasker, json={"title": "Check pivot 4"}
    )
    assert made.status_code == 201, made.text
    assert client.get(f"/v1/farms/{farm.id}/people", headers=tasker).status_code == 403


def test_chosen_blocks(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    north = _block(client, farm, owner, "North")
    south = _block(client, farm, owner, "South")
    staff = _join(
        client,
        _invite(client, farm, owner, parts=["blocks_maps"], all_blocks=False, block_ids=[north]),
    )
    names = [b["name"] for b in client.get(f"/v1/farms/{farm.id}/blocks", headers=staff).json()]
    assert names == ["North"]
    assert client.get(f"/v1/blocks/{north}", headers=staff).status_code == 200
    assert client.get(f"/v1/blocks/{south}", headers=staff).status_code == 404

    bad = client.post(
        f"/v1/farms/{farm.id}/invites",
        headers=owner,
        json={"first_name": "B", "email": "b@x.com", "job": "worker", "all_blocks": False},
    )
    assert bad.status_code == 422
    assert bad.json()["fields"]["block_ids"] == "access.blocks_required"


def test_money_hidden_and_writes_refused(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    product = _product(client, farm, owner)
    _price(
        client,
        farm,
        owner,
        {
            "resource": "product",
            "product_id": product["id"],
            "valid_from": "2026-01-01",
            "dzd_per_unit": "1200",
        },
    )
    _price(
        client,
        farm,
        owner,
        {"resource": "labour_h", "valid_from": "2026-01-01", "dzd_per_unit": "300"},
    )

    staff = _join(client, _invite(client, farm, owner, parts=["pests_spraying"]))
    prices = client.get(f"/v1/farms/{farm.id}/prices", headers=staff)
    assert prices.status_code == 200
    assert prices.headers["X-Money-Hidden"] == "fuel_genset,inputs,sales,wages"
    rows = prices.json()["prices"] if isinstance(prices.json(), dict) else prices.json()
    assert all(row["dzd_per_unit"] is None and row["money_hidden"] for row in rows)

    refused = client.post(
        f"/v1/farms/{farm.id}/prices",
        headers=staff,
        json={"resource": "fuel_l", "valid_from": "2026-01-01", "dzd_per_unit": "45"},
    )
    assert refused.status_code == 403
    assert refused.json()["code"] == "money.forbidden"

    # Input prices on: product amounts show, wages stay hidden.
    inputs = _join(
        client,
        _invite(
            client, farm, owner, email="i@example.com", parts=["pests_spraying"], money=["inputs"]
        ),
    )
    body = client.get(f"/v1/farms/{farm.id}/prices", headers=inputs).json()
    rows = body["prices"] if isinstance(body, dict) else body
    by_resource = {row["resource"]: row["dzd_per_unit"] for row in rows}
    assert by_resource["product"] is not None
    assert by_resource["labour_h"] is None

    # The owner sees every amount and no header.
    full = client.get(f"/v1/farms/{farm.id}/prices", headers=owner)
    assert "X-Money-Hidden" not in full.headers


def test_edit_access_and_remove(client: TestClient, make_user, make_farm, auth_header: OWN) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    invite = _invite(client, farm, owner)
    staff = _join(client, invite)
    person = client.get(f"/v1/farms/{farm.id}/people", headers=owner).json()["people"][0]["worker"]
    no_match = client.put(
        f"/v1/farms/{farm.id}/people/{person['id']}/access",
        headers=owner,
        json={"job": "scout", "parts": ["pests_spraying"]},
    )
    assert no_match.status_code == 428
    changed = client.put(
        f"/v1/farms/{farm.id}/people/{person['id']}/access",
        headers={**owner, "If-Match": str(person["version"])},
        json={"job": "scout", "parts": ["pests_spraying"], "money": ["wages"]},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["role"] == "scout"
    assert changed.json()["access"]["money"] == ["wages"]
    assert client.get(f"/v1/farms/{farm.id}/blocks", headers=staff).status_code == 403

    removed = client.delete(
        f"/v1/farms/{farm.id}/people/{person['id']}/access",
        headers={**owner, "If-Match": str(changed.json()["version"])},
    )
    assert removed.status_code == 200
    assert removed.json()["status"] == "removed"
    assert client.get(f"/v1/farms/{farm.id}", headers=staff).status_code == 404


def test_expired_and_resent_invites(
    client: TestClient, db: Session, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    first = _invite(client, farm, owner)
    worker_id = first["person"]["id"]
    resent = client.post(f"/v1/farms/{farm.id}/people/{worker_id}/invite/resend", headers=owner)
    assert resent.status_code == 200
    assert client.get(f"/v1/invites/{_token(first['invite_url'])}").status_code == 404
    token = _token(resent.json()["invite_url"])
    row = db.scalar(
        select(WorkerInvite).where(
            WorkerInvite.accepted_at.is_(None), WorkerInvite.revoked_at.is_(None)
        )
    )
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert client.get(f"/v1/invites/{token}").status_code == 410


def test_existing_account_joins_with_its_password(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    make_user("ali@example.com", "already-mine-1")
    invite = _invite(client, farm, owner)
    token = _token(invite["invite_url"])
    assert client.get(f"/v1/invites/{token}").json()["account_exists"] is True
    wrong = client.post(
        f"/v1/invites/{token}/accept", json={"first_name": "Ali", "password": PASSWORD}
    )
    assert wrong.status_code == 401
    ok = client.post(
        f"/v1/invites/{token}/accept", json={"first_name": "Ali", "password": "already-mine-1"}
    )
    assert ok.status_code == 200


def test_admin_read_only_clients_suspend_logo_reset(
    client: TestClient, db: Session, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    admin_user = make_user("admin@agrect.app", "admin-password")
    admin_user.is_admin = True
    db.commit()
    admin = auth_header(admin_user)

    assert client.get("/v1/admin/clients", headers=owner).status_code == 403
    clients = client.get("/v1/admin/clients", headers=admin).json()["clients"]
    assert [c["farm_name"] for c in clients] == ["Green Valley"]
    assert clients[0]["owner"]["email"] == "owner@agrect.app"

    assert client.get(f"/v1/farms/{farm.id}/blocks", headers=admin).status_code == 200
    write = client.post(f"/v1/farms/{farm.id}/blocks", headers=admin, json={"name": "X"})
    assert write.status_code == 403
    assert write.json()["code"] == "access.read_only"

    logo = client.put(
        f"/v1/admin/farms/{farm.id}/logo",
        headers=admin,
        files={"file": ("logo.png", _PNG, "image/png")},
    )
    assert logo.status_code == 204
    assert client.get(f"/v1/farms/{farm.id}", headers=owner).json()["has_logo"] is True
    shown = client.get(f"/v1/farms/{farm.id}/logo", headers=owner)
    assert shown.status_code == 200 and shown.content == _PNG
    bad = client.put(
        f"/v1/farms/{farm.id}/logo",
        headers=owner,
        files={"file": ("x.png", b"not an image", "image/png")},
    )
    assert bad.status_code == 422

    assert client.post(f"/v1/admin/farms/{farm.id}/suspend", headers=admin).status_code == 204
    suspended = client.get(f"/v1/farms/{farm.id}", headers=owner)
    assert suspended.status_code == 403
    assert suspended.json()["code"] == "farm.suspended"
    assert client.get(f"/v1/farms/{farm.id}", headers=admin).status_code == 200
    assert client.delete(f"/v1/admin/farms/{farm.id}/suspend", headers=admin).status_code == 204
    assert client.get(f"/v1/farms/{farm.id}", headers=owner).status_code == 200

    owner_id = clients[0]["owner"]["id"]
    reset = client.post(f"/v1/admin/users/{owner_id}/password-reset", headers=admin)
    assert reset.status_code == 200
    token = _token(reset.json()["reset_url"])
    assert re.search(r"/reset-password/", reset.json()["reset_url"])
    used = client.post(f"/v1/auth/password-reset/{token}", json={"password": "brand-new-pass"})
    assert used.status_code == 200
    login = client.post(
        "/v1/auth/login", json={"email": "owner@agrect.app", "password": "brand-new-pass"}
    )
    assert login.status_code == 200
    again = client.post(f"/v1/auth/password-reset/{token}", json={"password": "another-pass-1"})
    assert again.status_code == 410


def test_person_photo_for_staff_without_app(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    worker = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Omar", "role": "worker", "kind": "seasonal"},
    )
    assert worker.status_code == 201, worker.text
    assert worker.json()["status"] == "no_app"
    wid = worker.json()["id"]
    put = client.put(
        f"/v1/farms/{farm.id}/people/{wid}/photo",
        headers=owner,
        files={"file": ("p.png", _PNG, "image/png")},
    )
    assert put.status_code == 200
    assert put.json()["has_photo"] is True
    got = client.get(f"/v1/farms/{farm.id}/people/{wid}/photo", headers=owner)
    assert got.status_code == 200 and got.content == _PNG


def test_done_by_defaults_and_staff_without_app(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    omar = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Omar", "role": "worker", "kind": "seasonal"},
    ).json()
    entered = client.post(
        f"/v1/farms/{farm.id}/tasks",
        headers=owner,
        json={"title": "Weed row 4", "status": "done", "done_by_worker_id": omar["id"]},
    )
    assert entered.status_code == 201, entered.text
    done_by = entered.json()["done_by"]
    assert done_by["name"] == "Omar"
    assert done_by["entered_by_name"] == "owner@agrect.app"
    assert done_by["differs"] is True

    unknown = client.post(
        f"/v1/farms/{farm.id}/tasks",
        headers=owner,
        json={"title": "X", "status": "done", "done_by_worker_id": str(farm.id)},
    )
    assert unknown.status_code == 422
    assert unknown.json()["fields"]["done_by_worker_id"] == "done_by.unknown"

    staff = _join(client, _invite(client, farm, owner, parts=["team_tasks"], can_add=True))
    own = client.post(
        f"/v1/farms/{farm.id}/tasks", headers=staff, json={"title": "Fix valve", "status": "done"}
    ).json()["done_by"]
    assert own["name"] == "Ali Benali"
    assert own["differs"] is False


def test_done_by_when_a_task_is_marked_done(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    base = f"/v1/farms/{farm.id}/tasks"
    omar = client.post(
        f"/v1/farms/{farm.id}/workers",
        headers=owner,
        json={"name": "Omar", "role": "worker", "kind": "seasonal"},
    ).json()
    staff = _join(client, _invite(client, farm, owner, parts=["team_tasks"], can_add=True))

    task = client.post(base, headers=owner, json={"title": "Clean filters"}).json()
    assert task["done_by"] is None
    done = client.patch(
        f"{base}/{task['id']}", headers={**staff, "If-Match": "1"}, json={"status": "done"}
    )
    assert done.status_code == 200, done.text
    assert done.json()["done_by"]["name"] == "Ali Benali"

    reopened = client.patch(
        f"{base}/{task['id']}", headers={**owner, "If-Match": "2"}, json={"status": "todo"}
    ).json()
    assert reopened["done_by"] is None
    redone = client.patch(
        f"{base}/{task['id']}",
        headers={**owner, "If-Match": "3"},
        json={"status": "done", "done_by_worker_id": omar["id"]},
    ).json()["done_by"]
    assert redone["name"] == "Omar"
    assert redone["differs"] is True


def test_harvest_edit_by_member_picking_me(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    farm, owner = _setup(make_user, make_farm, auth_header)
    block_id = str(_harvest_block(client, farm, owner)["id"])
    created = client.post(
        f"/v1/blocks/{block_id}/harvest",
        headers=owner,
        json={
            "date": str(datetime.now(UTC).date()),
            "quantity": "500",
            "unit": "kg",
            "basis": "block",
        },
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    member = _join(client, _invite(client, farm, owner, parts=["growth_harvest"], can_add=True))

    edited = client.patch(
        f"/v1/blocks/{block_id}/harvest/{entry['id']}",
        headers={**member, "If-Match": str(entry["version"])},
        json={"done_by_worker_id": None},
    )
    assert edited.status_code == 200, edited.text
    done_by = edited.json()["done_by"]
    assert done_by["name"] == "Ali Benali"
    assert done_by["entered_by_name"] == "owner@agrect.app"
    assert done_by["differs"] is True


def test_admin_creates_client_with_set_password_link(
    client: TestClient, db: Session, make_user, auth_header: OWN
) -> None:
    admin_user = make_user("admin@agrect.app", "admin-password")
    admin_user.is_admin = True
    db.commit()
    admin = auth_header(admin_user)
    bad = client.post(
        "/v1/admin/clients",
        headers=admin,
        json={"farm_name": "", "owner_name": "Karim", "owner_email": "nope", "owner_phone": "0550"},
    )
    assert bad.status_code == 422
    assert set(bad.json()["fields"]) == {"farm_name", "owner_email", "owner_phone"}
    made = client.post(
        "/v1/admin/clients",
        headers=admin,
        json={
            "farm_name": "Sunfield Pivots",
            "owner_name": "Karim Haddad",
            "owner_email": "karim@sunfield.example",
            "owner_phone": "+213550000000",
            "workspaces": "both",
        },
    )
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["client"]["status"] == "setup_not_finished"
    assert body["client"]["workspaces"] == "both"
    assert "Sunfield Pivots" in mailer.OUTBOX[-1].subject
    token = _token(body["set_password_url"])
    chosen = client.post(f"/v1/auth/password-reset/{token}", json={"password": "karim-pass-1"})
    assert chosen.status_code == 200
    login = client.post(
        "/v1/auth/login", json={"email": "karim@sunfield.example", "password": "karim-pass-1"}
    )
    assert login.status_code == 200
    clients = client.get("/v1/admin/clients", headers=admin).json()["clients"]
    assert clients[0]["last_sign_in_at"] is not None


def test_farm_logo_upload_replace_remove_by_right(
    client: TestClient, make_user, make_farm, auth_header: OWN
) -> None:
    """P6b: the owner and people with farm settings and add change the logo; others only see it."""
    farm, owner = _setup(make_user, make_farm, auth_header)
    url = f"/v1/farms/{farm.id}/logo"
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 64

    def put(headers: dict[str, str], data: bytes = _PNG, mime: str = "image/png"):
        return client.put(url, headers=headers, files={"file": ("logo", data, mime)})

    def member(email: str, **access: object) -> dict[str, str]:
        return _join(client, _invite(client, farm, owner, email=email, **access))

    editor = member("editor@example.com", parts=["farm_settings"], can_add=True)
    viewer = member("viewer@example.com", parts=["farm_settings"], can_add=False)
    other_part = member("blocks@example.com", parts=["blocks_maps"], can_add=True)
    stranger = make_user("other@agrect.app", "other-password")
    make_farm(stranger, "Other farm", "35.6", "4.2")

    assert client.get(url, headers=owner).status_code == 404
    assert put(owner).status_code == 204
    before = client.get(f"/v1/farms/{farm.id}", headers=owner).json()["version"]
    assert put(editor, jpeg, "image/jpeg").status_code == 204
    replaced = client.get(f"/v1/farms/{farm.id}", headers=viewer).json()
    assert replaced["has_logo"] is True and replaced["version"] == before + 1

    for headers in (viewer, other_part):
        assert put(headers).status_code == 403
        assert client.delete(url, headers=headers).status_code == 403
        assert client.get(url, headers=headers).content == jpeg
    outside = auth_header(stranger)
    assert put(outside).status_code == 404
    assert client.get(url, headers=outside).status_code == 404
    assert client.delete(url, headers=outside).status_code == 404

    wrong = put(owner, b"%PDF-1.7", "application/pdf")
    assert (wrong.status_code, wrong.json()["fields"]) == (422, {"file": "image.file_type"})
    big = put(owner, _PNG + b"\x00" * (5 * 1024 * 1024))
    assert (big.status_code, big.json()["fields"]) == (422, {"file": "image.file_too_large"})
    assert client.get(url, headers=owner).content == jpeg

    assert client.delete(url, headers=editor).status_code == 204
    assert client.get(f"/v1/farms/{farm.id}", headers=owner).json()["has_logo"] is False
    assert client.get(url, headers=owner).status_code == 404
