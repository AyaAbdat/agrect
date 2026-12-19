"""Invites, per-person access, photos, logos and the admin account (D-123)."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import ACTIONS, MONEY, PARTS, Access, resolve_access
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mailer import Mail, send
from app.core.security import create_access_token, hash_password, verify_password
from app.modules.access import emails
from app.modules.access.files import remove_image, store_image
from app.modules.access.schemas import (
    AcceptIn,
    AccessIn,
    ClientCreatedOut,
    ClientIn,
    ClientListOut,
    ClientOut,
    ClientOwnerOut,
    InviteIn,
    InviteOut,
    InvitePublicOut,
    MyAccessOut,
    ResetOut,
)
from app.modules.auth.models import AppUser, PasswordReset
from app.modules.auth.schemas import TokenOut
from app.modules.farms.models import Farm
from app.modules.labour.models import Worker, WorkerInvite, WorkerKind
from app.modules.labour.service import _worker_out
from app.modules.registry.models import Block, RecordVersion

INVITE_DAYS = 7
RESET_HOURS = 24
PASSWORD_MIN = 8
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _now() -> datetime:
    return datetime.now(UTC)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip().strip('"')
    try:
        presented = int(token)
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _history(
    db: Session, row: Worker, user: AppUser, changed: list[str], reason: str | None
) -> None:
    db.add(
        RecordVersion(
            farm_id=row.farm_id,
            entity_type="worker",
            entity_id=row.id,
            version=row.version,
            changed_fields=changed,
            reason=reason,
            user_id=user.id,
            changed_at=_now(),
        )
    )


# --- my access -------------------------------------------------------------


def my_access(db: Session, user: AppUser, farm: Farm) -> MyAccessOut:
    access = resolve_access(db, user, farm)
    if access is None:  # get_current_farm already checked; kept for type narrowing
        raise AppError("farm.not_found", 404)
    return _access_out(access)


def _access_out(access: Access) -> MyAccessOut:
    return MyAccessOut(
        kind=access.kind,  # type: ignore[arg-type]
        worker_id=access.worker_id,
        parts=[p for p in PARTS if p in access.parts],
        all_blocks=access.all_blocks,
        block_ids=sorted(access.block_ids),
        can_add=access.can_add,
        actions=[a for a in ACTIONS if a in access.actions],
        money=[m for m in MONEY if m in access.money],
        read_only=access.kind == "admin",
    )


# --- access switches -------------------------------------------------------


def _checked_access(db: Session, farm: Farm, body: AccessIn) -> dict[str, object]:
    errors: dict[str, str] = {}
    if any(p not in PARTS for p in body.parts):
        errors["parts"] = "access.part_unknown"
    if any(a not in ACTIONS for a in body.actions):
        errors["actions"] = "access.action_unknown"
    if any(m not in MONEY for m in body.money):
        errors["money"] = "access.money_unknown"
    block_ids = list(dict.fromkeys(body.block_ids))
    if not body.all_blocks:
        if not block_ids:
            errors["block_ids"] = "access.blocks_required"
        else:
            found = set(
                db.scalars(
                    select(Block.id).where(Block.farm_id == farm.id, Block.id.in_(block_ids))
                ).all()
            )
            if len(found) != len(block_ids):
                errors["block_ids"] = "access.block_unknown"
    if errors:
        raise AppError("validation_error", 422, errors)
    return {
        "role": body.job,
        "parts": [p for p in PARTS if p in body.parts],
        "all_blocks": body.all_blocks,
        "block_ids": [] if body.all_blocks else block_ids,
        "can_add": body.can_add,
        "actions": [a for a in ACTIONS if a in body.actions],
        "money": [m for m in MONEY if m in body.money],
    }


def _person_or_404(db: Session, farm: Farm, worker_id: uuid.UUID) -> Worker:
    row = db.get(Worker, worker_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("worker.not_found", 404)
    return row


def update_access(
    db: Session,
    farm: Farm,
    user: AppUser,
    worker_id: uuid.UUID,
    body: AccessIn,
    if_match: str | None,
) -> object:
    row = _person_or_404(db, farm, worker_id)
    _require_if_match(row.version, if_match)
    values = _checked_access(db, farm, body)
    changed = [key for key, value in values.items() if getattr(row, key) != value]
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = _now()
    db.flush()
    _history(db, row, user, changed, None)
    db.commit()
    db.refresh(row)
    return _worker_out(row)


def remove_access(
    db: Session, farm: Farm, user: AppUser, worker_id: uuid.UUID, if_match: str | None
) -> object:
    """Remove from farm: no more login on this farm; the person stays in the records."""
    row = _person_or_404(db, farm, worker_id)
    _require_if_match(row.version, if_match)
    for invite in db.scalars(
        select(WorkerInvite).where(
            WorkerInvite.worker_id == row.id,
            WorkerInvite.accepted_at.is_(None),
            WorkerInvite.revoked_at.is_(None),
        )
    ):
        invite.revoked_at = _now()
    row.status = "removed"
    row.active = False
    row.user_id = None
    row.version += 1
    row.updated_at = _now()
    db.flush()
    _history(db, row, user, ["status", "active"], None)
    db.commit()
    db.refresh(row)
    return _worker_out(row)


# --- invites ---------------------------------------------------------------


def _display_name(first: str, last: str | None) -> str:
    return f"{first} {last}".strip() if last else first


def _unique_name(db: Session, farm: Farm, wanted: str, worker_id: uuid.UUID | None) -> str:
    """Worker names are unique per farm: add a number when the name is already used."""
    name = wanted
    n = 2
    while True:
        stmt = select(Worker.id).where(Worker.farm_id == farm.id, Worker.name == name)
        if worker_id is not None:
            stmt = stmt.where(Worker.id != worker_id)
        if db.scalar(stmt.limit(1)) is None:
            return name
        name = f"{wanted} ({n})"
        n += 1


def _new_invite(db: Session, farm: Farm, row: Worker, user: AppUser) -> tuple[str, WorkerInvite]:
    for old in db.scalars(
        select(WorkerInvite).where(
            WorkerInvite.worker_id == row.id,
            WorkerInvite.accepted_at.is_(None),
            WorkerInvite.revoked_at.is_(None),
        )
    ):
        old.revoked_at = _now()
    token = secrets.token_urlsafe(32)
    invite = WorkerInvite(
        farm_id=farm.id,
        worker_id=row.id,
        token_hash=_hash(token),
        expires_at=_now() + timedelta(days=INVITE_DAYS),
        created_by=user.id,
    )
    db.add(invite)
    return token, invite


def _send_invite(farm: Farm, row: Worker, token: str, language: str) -> tuple[bool, str]:
    url = f"{get_settings().app_url.rstrip('/')}/invite/{token}"
    subject, text, html = emails.invite_email(
        language=language,
        farm=farm.name,
        first_name=row.first_name or row.name,
        job=row.role.value,
        parts=list(row.parts),
        can_add=row.can_add,
        url=url,
    )
    sent = send(
        Mail(to_email=row.email or "", to_name=row.name, subject=subject, text=text, html=html)
    )
    return sent, url


def invite(db: Session, farm: Farm, user: AppUser, body: InviteIn) -> InviteOut:
    first = _clean(body.first_name)
    last = _clean(body.last_name)
    email = (_clean(body.email) or "").lower()
    errors: dict[str, str] = {}
    if first is None:
        errors["first_name"] = "invite.first_name_required"
    if not _EMAIL.match(email):
        errors["email"] = "invite.email_invalid"
    owner = db.get(AppUser, farm.owner_user_id)
    if owner is not None and owner.email == email:
        errors["email"] = "invite.email_is_owner"
    if errors:
        raise AppError("validation_error", 422, errors)
    values = _checked_access(db, farm, body)
    existing = db.scalar(
        select(Worker).where(
            Worker.farm_id == farm.id,
            func.lower(Worker.email) == email,
            Worker.status.in_(("invited", "active")),
        )
    )
    if existing is not None:
        raise AppError("validation_error", 422, {"email": "invite.already_member"})
    row = Worker(
        farm_id=farm.id,
        name=_unique_name(db, farm, _display_name(first or "", last), None),
        first_name=first,
        last_name=last,
        email=email,
        kind=WorkerKind.permanent,
        status="invited",
        active=True,
        version=1,
        created_by=user.id,
        updated_at=_now(),
        **values,
    )
    db.add(row)
    db.flush()
    _history(db, row, user, ["status", "parts", "money", "actions", "block_ids"], None)
    token, inv = _new_invite(db, farm, row, user)
    db.commit()
    db.refresh(row)
    sent, url = _send_invite(farm, row, token, body.language or user.language)
    out = _worker_out(row)
    out.invite_expires_at = inv.expires_at
    return InviteOut(person=out, email_sent=sent, invite_url=url, expires_at=inv.expires_at)


def resend_invite(db: Session, farm: Farm, user: AppUser, worker_id: uuid.UUID) -> InviteOut:
    row = _person_or_404(db, farm, worker_id)
    if row.status != "invited" or not row.email:
        raise AppError("invite.not_pending", 409)
    token, inv = _new_invite(db, farm, row, user)
    db.commit()
    db.refresh(row)
    sent, url = _send_invite(farm, row, token, user.language)
    out = _worker_out(row)
    out.invite_expires_at = inv.expires_at
    return InviteOut(person=out, email_sent=sent, invite_url=url, expires_at=inv.expires_at)


def _open_invite(db: Session, token: str) -> tuple[WorkerInvite, Worker, Farm]:
    inv = db.scalar(select(WorkerInvite).where(WorkerInvite.token_hash == _hash(token)))
    if inv is None or inv.revoked_at is not None:
        raise AppError("invite.not_found", 404)
    if inv.accepted_at is not None:
        raise AppError("invite.used", 410)
    if inv.expires_at <= _now():
        raise AppError("invite.expired", 410)
    row = db.get(Worker, inv.worker_id)
    farm = db.get(Farm, inv.farm_id)
    if row is None or farm is None or row.status != "invited":
        raise AppError("invite.not_found", 404)
    if farm.suspended_at is not None:
        raise AppError("farm.suspended", 403)
    return inv, row, farm


def read_invite(db: Session, token: str) -> InvitePublicOut:
    inv, row, farm = _open_invite(db, token)
    email = row.email or ""
    exists = db.scalar(select(AppUser.id).where(AppUser.email == email)) is not None
    return InvitePublicOut(
        farm_id=farm.id,
        farm_name=farm.name,
        first_name=row.first_name,
        last_name=row.last_name,
        email=email,
        job=row.role,
        parts=list(row.parts),
        can_add=row.can_add,
        expires_at=inv.expires_at,
        account_exists=exists,
    )


def accept_invite(db: Session, token: str, body: AcceptIn) -> TokenOut:
    inv, row, farm = _open_invite(db, token)
    first = _clean(body.first_name)
    last = _clean(body.last_name)
    if first is None:
        raise AppError("validation_error", 422, {"first_name": "invite.first_name_required"})
    email = row.email or ""
    user = db.scalar(select(AppUser).where(AppUser.email == email))
    if user is None:
        if len(body.password) < PASSWORD_MIN:
            raise AppError("validation_error", 422, {"password": "auth.password_too_short"})
        user = AppUser(
            email=email,
            password_hash=hash_password(body.password),
            name=_display_name(first, last),
            language="fr",
        )
        db.add(user)
        db.flush()
    elif not verify_password(body.password, user.password_hash):
        raise AppError("auth.invalid_credentials", 401)
    taken = db.scalar(
        select(Worker.id).where(
            Worker.farm_id == farm.id, Worker.user_id == user.id, Worker.id != row.id
        )
    )
    if taken is not None:
        raise AppError("invite.already_member", 409)
    row.first_name = first
    row.last_name = last
    row.name = _unique_name(db, farm, _display_name(first, last), row.id)
    row.user_id = user.id
    row.status = "active"
    row.version += 1
    row.updated_at = _now()
    inv.accepted_at = _now()
    db.commit()
    settings = get_settings()
    return TokenOut(
        access_token=create_access_token(user.id), expires_in_s=settings.jwt_expire_min * 60
    )


def invite_expiry_by_worker(db: Session, farm_id: uuid.UUID) -> dict[uuid.UUID, datetime]:
    rows = db.execute(
        select(WorkerInvite.worker_id, func.max(WorkerInvite.expires_at))
        .where(
            WorkerInvite.farm_id == farm_id,
            WorkerInvite.accepted_at.is_(None),
            WorkerInvite.revoked_at.is_(None),
        )
        .group_by(WorkerInvite.worker_id)
    ).all()
    return {worker_id: expires for worker_id, expires in rows}


# --- photos and logo -------------------------------------------------------


def set_person_photo(
    db: Session, farm: Farm, worker_id: uuid.UUID, stream: BinaryIO, content_type: str | None
) -> object:
    row = _person_or_404(db, farm, worker_id)
    media = get_settings().media_dir
    path, mime = store_image(media, f"{farm.id}/people", stream, content_type)
    remove_image(media, row.photo_path)
    row.photo_path, row.photo_mime = path, mime
    row.version += 1
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _worker_out(row)


def clear_person_photo(db: Session, farm: Farm, worker_id: uuid.UUID) -> object:
    row = _person_or_404(db, farm, worker_id)
    remove_image(get_settings().media_dir, row.photo_path)
    row.photo_path = row.photo_mime = None
    row.version += 1
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _worker_out(row)


def person_photo(db: Session, farm: Farm, worker_id: uuid.UUID) -> tuple[str, str]:
    row = _person_or_404(db, farm, worker_id)
    if row.photo_path and row.photo_mime:
        return row.photo_path, row.photo_mime
    if row.user_id is not None:
        user = db.get(AppUser, row.user_id)
        if user is not None and user.photo_path and user.photo_mime:
            return user.photo_path, user.photo_mime
    raise AppError("image.not_found", 404)


def set_my_photo(db: Session, user: AppUser, stream: BinaryIO, content_type: str | None) -> None:
    media = get_settings().media_dir
    path, mime = store_image(media, f"users/{user.id}", stream, content_type)
    remove_image(media, user.photo_path)
    user.photo_path, user.photo_mime = path, mime
    db.commit()


def clear_my_photo(db: Session, user: AppUser) -> None:
    remove_image(get_settings().media_dir, user.photo_path)
    user.photo_path = user.photo_mime = None
    db.commit()


def set_logo(db: Session, farm: Farm, stream: BinaryIO, content_type: str | None) -> None:
    media = get_settings().media_dir
    path, mime = store_image(media, f"{farm.id}/branding", stream, content_type)
    remove_image(media, farm.logo_path)
    farm.logo_path, farm.logo_mime = path, mime
    farm.version += 1
    farm.updated_at = _now()
    db.commit()


def clear_logo(db: Session, farm: Farm) -> None:
    remove_image(get_settings().media_dir, farm.logo_path)
    farm.logo_path = farm.logo_mime = None
    farm.version += 1
    farm.updated_at = _now()
    db.commit()


# --- admin -----------------------------------------------------------------


NO_SIGN_IN_DAYS = 14


def _clients(db: Session, farms: list[Farm]) -> list[ClientOut]:
    ids = [farm.id for farm in farms]
    blocks = dict(
        db.execute(  # type: ignore[arg-type]
            select(Block.farm_id, func.count())
            .where(Block.farm_id.in_(ids))
            .group_by(Block.farm_id)
        ).all()
    )
    people = dict(
        db.execute(  # type: ignore[arg-type]
            select(Worker.farm_id, func.count())
            .where(Worker.farm_id.in_(ids), Worker.status != "removed")
            .group_by(Worker.farm_id)
        ).all()
    )
    logins = dict(
        db.execute(  # type: ignore[arg-type]
            select(Worker.farm_id, func.count())
            .where(Worker.farm_id.in_(ids), Worker.status == "active")
            .group_by(Worker.farm_id)
        ).all()
    )
    member_last = dict(
        db.execute(  # type: ignore[arg-type]
            select(Worker.farm_id, func.max(AppUser.last_login_at))
            .join(AppUser, AppUser.id == Worker.user_id)
            .where(Worker.farm_id.in_(ids), Worker.status == "active")
            .group_by(Worker.farm_id)
        ).all()
    )
    owners = {
        u.id: u
        for u in db.scalars(select(AppUser).where(AppUser.id.in_({f.owner_user_id for f in farms})))
    }
    out: list[ClientOut] = []
    cutoff = _now() - timedelta(days=NO_SIGN_IN_DAYS)
    for farm in farms:
        owner = owners[farm.owner_user_id]
        times = [t for t in (owner.last_login_at, member_last.get(farm.id)) if t is not None]
        last = max(times) if times else None
        if farm.suspended_at is not None:
            status = "suspended"
        elif farm.location is None or blocks.get(farm.id, 0) == 0:
            status = "setup_not_finished"
        elif last is None or last < cutoff:
            status = "no_sign_in"
        else:
            status = "active"
        out.append(
            ClientOut(
                farm_id=farm.id,
                farm_name=farm.name,
                workspaces=farm.workspaces,  # type: ignore[arg-type]
                status=status,  # type: ignore[arg-type]
                last_sign_in_at=last,
                owner=ClientOwnerOut(id=owner.id, email=owner.email, name=owner.name),
                blocks=blocks.get(farm.id, 0),
                people=people.get(farm.id, 0),
                logins=logins.get(farm.id, 0),
                suspended=farm.suspended_at is not None,
                has_logo=farm.logo_path is not None,
                created_at=farm.created_at,
            )
        )
    return out


def list_clients(db: Session) -> ClientListOut:
    farms = list(db.scalars(select(Farm).order_by(Farm.name, Farm.id)).all())
    return ClientListOut(clients=_clients(db, farms))


def create_client(db: Session, body: ClientIn) -> ClientCreatedOut:
    """Admin › New client: the farm and its owner; the owner gets a link to choose a password."""
    farm_name = _clean(body.farm_name)
    owner_name = _clean(body.owner_name)
    email = (_clean(body.owner_email) or "").lower()
    errors: dict[str, str] = {}
    if farm_name is None:
        errors["farm_name"] = "client.farm_name_required"
    if owner_name is None:
        errors["owner_name"] = "client.owner_name_required"
    if not _EMAIL.match(email):
        errors["owner_email"] = "client.email_invalid"
    phone = _clean(body.owner_phone)
    if phone is not None and not re.match(r"^\+[1-9]\d{1,14}$", phone):
        errors["owner_phone"] = "client.phone_invalid"
    if errors:
        raise AppError("validation_error", 422, errors)
    owner = db.scalar(select(AppUser).where(AppUser.email == email))
    if owner is None:
        owner = AppUser(
            email=email,
            # Nobody knows this password: the owner sets their own from the emailed link.
            password_hash=hash_password(secrets.token_urlsafe(32)),
            name=owner_name,
            phone=phone,
            language=body.language,
        )
        db.add(owner)
        db.flush()
    elif owner.is_admin:
        raise AppError("validation_error", 422, {"owner_email": "client.email_is_admin"})
    farm = Farm(owner_user_id=owner.id, name=farm_name or "", workspaces=body.workspaces)
    db.add(farm)
    token = secrets.token_urlsafe(32)
    db.add(
        PasswordReset(
            user_id=owner.id,
            token_hash=_hash(token),
            expires_at=_now() + timedelta(days=INVITE_DAYS),
        )
    )
    db.commit()
    db.refresh(farm)
    url = f"{get_settings().app_url.rstrip('/')}/reset-password/{token}"
    subject, text, html = emails.welcome_email(
        language=body.language, farm=farm.name, name=owner_name or "", url=url
    )
    sent = send(
        Mail(to_email=owner.email, to_name=owner.name, subject=subject, text=text, html=html)
    )
    return ClientCreatedOut(client=_clients(db, [farm])[0], email_sent=sent, set_password_url=url)


def admin_farm(db: Session, farm_id: uuid.UUID) -> Farm:
    farm = db.get(Farm, farm_id)
    if farm is None:
        raise AppError("farm.not_found", 404)
    return farm


def set_suspended(db: Session, farm: Farm, suspended: bool) -> None:
    farm.suspended_at = _now() if suspended else None
    farm.version += 1
    farm.updated_at = _now()
    db.commit()


def password_reset(db: Session, user_id: uuid.UUID) -> ResetOut:
    user = db.get(AppUser, user_id)
    if user is None:
        raise AppError("user.not_found", 404)
    for old in db.scalars(
        select(PasswordReset).where(
            PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None)
        )
    ):
        old.used_at = _now()
    token = secrets.token_urlsafe(32)
    row = PasswordReset(
        user_id=user.id, token_hash=_hash(token), expires_at=_now() + timedelta(hours=RESET_HOURS)
    )
    db.add(row)
    db.commit()
    url = f"{get_settings().app_url.rstrip('/')}/reset-password/{token}"
    subject, text, html = emails.reset_email(language=user.language, url=url)
    sent = send(Mail(to_email=user.email, to_name=user.name, subject=subject, text=text, html=html))
    return ResetOut(email_sent=sent, reset_url=url, expires_at=row.expires_at)


def use_password_reset(db: Session, token: str, password: str) -> TokenOut:
    row = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == _hash(token)))
    if row is None:
        raise AppError("reset.not_found", 404)
    if row.used_at is not None or row.expires_at <= _now():
        raise AppError("reset.expired", 410)
    if len(password) < PASSWORD_MIN:
        raise AppError("validation_error", 422, {"password": "auth.password_too_short"})
    user = db.get(AppUser, row.user_id)
    if user is None:
        raise AppError("reset.not_found", 404)
    user.password_hash = hash_password(password)
    row.used_at = _now()
    db.commit()
    settings = get_settings()
    return TokenOut(
        access_token=create_access_token(user.id), expires_in_s=settings.jwt_expire_min * 60
    )
