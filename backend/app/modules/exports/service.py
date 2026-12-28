"""Making, sending and sharing export files (D-138)."""

from __future__ import annotations

import hashlib
import html
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from docx.image.image import Image as DocxImage
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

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
    PrintOut,
)
from app.modules.exports.texts import tx
from app.modules.farms.models import Farm

logger = logging.getLogger(__name__)
LINK_DAYS = 7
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


def _add_link(db: Session, farm: Farm, user: AppUser, file: ExportFile) -> ExportLinkOut:
    now = datetime.now(UTC)
    db.execute(delete(ExportLink).where(ExportLink.expires_at <= now))
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(days=LINK_DAYS)
    db.add(
        ExportLink(
            farm_id=farm.id,
            created_by=user.id,
            token_hash=_hash(token),
            file_name=file.name,
            mime=file.mime,
            content=file.content,
            expires_at=expires_at,
        )
    )
    db.commit()
    url = f"{get_settings().app_url.rstrip('/')}/v1/exports/{token}"
    return ExportLinkOut(url=url, file_name=file.name, expires_at=expires_at)


def create_link(db: Session, farm: Farm, user: AppUser, body: ExportIn) -> ExportLinkOut:
    return _add_link(db, farm, user, _file(farm, build_report(db, farm, body), body))


def open_link(db: Session, token: str) -> ExportFile:
    """The file of a link, for anyone who has it. The same answer for unknown and expired."""
    row = db.scalar(select(ExportLink).where(ExportLink.token_hash == _hash(token)))
    farm = None if row is None else db.get(Farm, row.farm_id)
    if (
        row is None
        or farm is None
        or farm.suspended_at is not None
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
    file = _file(farm, build_report(db, farm, body), body)
    who = user.name or user.email
    if body.format == "pdf":
        link = _add_link(db, farm, user, file)
        day = link.expires_at.date()
        text = tx(body.language, "mail.link", who=who, farm=farm.name, day=day)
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
