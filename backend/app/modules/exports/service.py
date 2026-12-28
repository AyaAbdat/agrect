"""Making, sending and sharing export files (D-138)."""

from __future__ import annotations

import hashlib
import html
import logging
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from docx.image.image import Image as DocxImage
from sqlalchemy import select, update
from sqlalchemy.orm import Session, defer

from app.core.access import current_access
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mailer import Attachment, Mail, send
from app.modules.access.files import image_path
from app.modules.auth.models import AppUser
from app.modules.exports.models import ExportLink
from app.modules.exports.naming import safe_name
from app.modules.exports.render import DOCX_MIME, XLSX_MIME, print_data, to_docx, to_xlsx
from app.modules.exports.reports import Report, build_report
from app.modules.exports.schemas import (
    ExportEmailIn,
    ExportEmailOut,
    ExportIn,
    ExportLinkOut,
    ExportLinkRowOut,
    ExportLinksOut,
    ExportShareIn,
    PrintOut,
)
from app.modules.exports.texts import tx
from app.modules.farms.models import Farm

logger = logging.getLogger(__name__)
LINK_HOURS = 24
LOG_ROWS = 200
_EMAIL = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")
# Word and Excel cannot show WEBP pictures: such a logo is left out, the name stays.
_OFFICE_LOGOS = ("image/png", "image/jpeg")


@dataclass(frozen=True)
class ExportFile:
    name: str
    mime: str
    content: bytes


def _logo(farm: Farm) -> bytes | None:
    if farm.logo_path is None or farm.logo_mime not in _OFFICE_LOGOS:
        return None
    try:
        blob = image_path(get_settings().media_dir, farm.logo_path).read_bytes()
        picture = DocxImage.from_blob(blob)
        usable = picture.px_width > 0 and picture.px_height > 0
    except Exception:  # a damaged picture must not stop the export
        logger.warning("logo of farm %s cannot be put in a file", farm.id)
        return None
    return blob if usable else None


def _file(farm: Farm, report: Report, body: ExportIn) -> ExportFile:
    """The Excel or Word file; a PDF request gives the Excel version of the report."""
    if body.format == "docx":
        name = safe_name(body.file_name, report.stem, "docx")
        return ExportFile(name, DOCX_MIME, to_docx(report, _logo(farm)))
    name = safe_name(body.file_name, report.stem, "xlsx")
    return ExportFile(name, XLSX_MIME, to_xlsx(report, _logo(farm)))


def make_export(db: Session, farm: Farm, body: ExportIn) -> ExportFile | PrintOut:
    report = build_report(db, farm, body)
    if body.format == "pdf":
        return print_data(report, safe_name(body.file_name, report.stem, "pdf"))
    return _file(farm, report, body)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _add_link(
    db: Session, farm: Farm, user: AppUser, file: ExportFile, *, amounts: bool
) -> ExportLinkOut:
    now = datetime.now(UTC)
    # Files of ended links go; their rows stay as the log.
    db.execute(
        update(ExportLink)
        .where(ExportLink.expires_at <= now, ExportLink.content.is_not(None))
        .values(content=None)
    )
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(hours=LINK_HOURS)
    db.add(
        ExportLink(
            farm_id=farm.id,
            created_by=user.id,
            token_hash=_hash(token),
            file_name=file.name,
            mime=file.mime,
            content=file.content,
            include_amounts=amounts,
            created_at=now,
            expires_at=expires_at,
        )
    )
    db.commit()
    url = f"{get_settings().app_url.rstrip('/')}/v1/exports/{token}"
    return ExportLinkOut(url=url, file_name=file.name, expires_at=expires_at)


def _shared_file(db: Session, farm: Farm, body: ExportShareIn) -> ExportFile:
    return _file(farm, build_report(db, farm, body, amounts=body.include_amounts), body)


def create_link(db: Session, farm: Farm, user: AppUser, body: ExportShareIn) -> ExportLinkOut:
    return _add_link(db, farm, user, _shared_file(db, farm, body), amounts=body.include_amounts)


def _require_owner() -> None:
    # The route is the owner's (access.py); the support view may not read who shared what.
    access = current_access()
    if access is not None and not access.is_owner:
        raise AppError("access.denied", 403)


def _link_rows(db: Session, rows: list[ExportLink]) -> list[ExportLinkRowOut]:
    ids = {row.created_by for row in rows} | {row.revoked_by for row in rows if row.revoked_by}
    names = {
        user.id: user.name or user.email
        for user in db.scalars(select(AppUser).where(AppUser.id.in_(ids)))
    }
    now = datetime.now(UTC)
    return [
        ExportLinkRowOut(
            id=row.id,
            file_name=row.file_name,
            created_by_name=names[row.created_by],
            created_at=row.created_at,
            expires_at=row.expires_at,
            include_amounts=row.include_amounts,
            status="revoked"
            if row.revoked_at is not None
            else ("expired" if row.expires_at <= now else "active"),
            revoked_at=row.revoked_at,
            revoked_by_name=names.get(row.revoked_by) if row.revoked_by else None,
            version=row.version,
        )
        for row in rows
    ]


def list_links(db: Session, farm: Farm) -> ExportLinksOut:
    """The newest links of the farm, ended ones too."""
    _require_owner()
    rows = db.scalars(
        select(ExportLink)
        .options(defer(ExportLink.content))
        .where(ExportLink.farm_id == farm.id)
        .order_by(ExportLink.created_at.desc(), ExportLink.id)
        .limit(LOG_ROWS)
    )
    return ExportLinksOut(links=_link_rows(db, list(rows)))


def revoke_link(
    db: Session, farm: Farm, user: AppUser, link_id: uuid.UUID, if_match: str | None
) -> ExportLinkRowOut:
    """Stops the link at once and removes its file; the row stays in the log."""
    _require_owner()
    row = db.scalar(
        select(ExportLink)
        .where(ExportLink.id == link_id, ExportLink.farm_id == farm.id)
        .with_for_update()
    )
    if row is None:
        raise AppError("export.link_not_found", 404)
    if if_match is None:
        raise AppError("conflict.version_required", 428)
    if if_match.strip().strip('"') != str(row.version):
        raise AppError("conflict.version", 409)
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        row.revoked_by = user.id
        row.content = None
        row.version += 1
        db.commit()
    return _link_rows(db, [row])[0]


def open_link(db: Session, token: str) -> ExportFile:
    """The file of a link, for anyone who has it. The same answer for unknown,
    expired and revoked."""
    row = db.scalar(select(ExportLink).where(ExportLink.token_hash == _hash(token)))
    farm = None if row is None else db.get(Farm, row.farm_id)
    if (
        row is None
        or farm is None
        or farm.suspended_at is not None
        or row.revoked_at is not None
        or row.content is None
        or row.expires_at <= datetime.now(UTC)
    ):
        raise AppError("export.link_not_found", 404)
    return ExportFile(row.file_name, row.mime, row.content)


def email_export(db: Session, farm: Farm, user: AppUser, body: ExportEmailIn) -> ExportEmailOut:
    to = body.email_to.strip()
    subject = " ".join(body.subject.split())
    errors: dict[str, str] = {}
    if not _EMAIL.fullmatch(to):
        errors["email_to"] = "export.email_invalid"
    if not subject:
        errors["subject"] = "export.subject_required"
    if errors:
        raise AppError("validation_error", 422, errors)
    file = _shared_file(db, farm, body)
    who = user.name or user.email
    if body.format == "pdf":
        link = _add_link(db, farm, user, file, amounts=body.include_amounts)
        end = link.expires_at.astimezone(ZoneInfo(farm.timezone))
        text = tx(
            body.language,
            "mail.link",
            who=who,
            farm=farm.name,
            day=end.date(),
            time=end.strftime("%H:%M"),
        )
        lines, attachments = [text, link.url], ()
        address = html.escape(link.url, quote=True)
        rich = f'<p>{html.escape(text)}</p><p><a href="{address}">{html.escape(file.name)}</a></p>'
    else:
        text = tx(body.language, "mail.attached", who=who, farm=farm.name)
        lines, attachments = [text, file.name], (Attachment(file.name, file.content),)
        rich = f"<p>{html.escape(text)}</p><p>{html.escape(file.name)}</p>"
    direction = "rtl" if body.language == "ar" else "ltr"
    sent = send(
        Mail(
            to_email=to,
            to_name=None,
            subject=subject,
            text="\n\n".join(lines),
            html=f'<div dir="{direction}">{rich}</div>',
            attachments=attachments,
        )
    )
    return ExportEmailOut(sent=sent, file_name=file.name)
