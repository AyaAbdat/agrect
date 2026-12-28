"""Transactional email (invites, password resets, exported files) through Brevo's HTTP API (D-123).

Without BREVO_API_KEY nothing is sent: the message is logged and kept in `OUTBOX` (tests
read it), and the caller still gets the link so the owner can copy it.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes


@dataclass(frozen=True)
class Mail:
    to_email: str
    to_name: str | None
    subject: str
    text: str
    html: str
    attachments: tuple[Attachment, ...] = ()


OUTBOX: list[Mail] = []


def mail_configured() -> bool:
    return bool(get_settings().brevo_api_key)


def send(mail: Mail) -> bool:
    """True when Brevo accepted the message; False when not configured or it failed."""
    settings = get_settings()
    if not settings.brevo_api_key:
        OUTBOX.append(mail)
        logger.info("mail not configured; not sent: %s to %s", mail.subject, mail.to_email)
        return False
    payload = {
        "sender": {"email": settings.mail_from_email, "name": settings.mail_from_name},
        "to": [{"email": mail.to_email, **({"name": mail.to_name} if mail.to_name else {})}],
        "subject": mail.subject,
        "textContent": mail.text,
        "htmlContent": mail.html,
    }
    if mail.attachments:
        payload["attachment"] = [
            {"name": file.name, "content": base64.b64encode(file.content).decode()}
            for file in mail.attachments
        ]
    try:
        response = httpx.post(
            BREVO_URL,
            json=payload,
            headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
            timeout=15,
        )
    except httpx.HTTPError:
        logger.exception("Brevo request failed for %s", mail.to_email)
        return False
    if response.status_code >= 300:
        logger.error("Brevo refused mail to %s: %s", mail.to_email, response.status_code)
        return False
    return True
