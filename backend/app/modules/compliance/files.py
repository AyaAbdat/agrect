"""Compliance files: PDF, JPEG, PNG or WEBP, read by magic bytes, stored like capture files."""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.errors import AppError

_CHUNK = 1024 * 1024
_UNSPECIFIC = frozenset({"", "application/octet-stream", "binary/octet-stream"})


@dataclass(frozen=True)
class DocFormat:
    extension: str
    mime: str
    declared: frozenset[str]


_PDF = DocFormat("pdf", "application/pdf", frozenset({"application/pdf", "application/x-pdf"}))
_JPEG = DocFormat("jpg", "image/jpeg", frozenset({"image/jpeg", "image/jpg", "image/pjpeg"}))
_PNG = DocFormat("png", "image/png", frozenset({"image/png"}))
_WEBP = DocFormat("webp", "image/webp", frozenset({"image/webp"}))


def sniff(head: bytes) -> DocFormat | None:
    """Format from the first bytes: %PDF-, JPEG SOI, PNG signature, RIFF…WEBP."""
    if head.startswith(b"%PDF-"):
        return _PDF
    if head.startswith(b"\xff\xd8\xff"):
        return _JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return _PNG
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return _WEBP
    return None


@dataclass(frozen=True)
class StoredDoc:
    relative_path: str
    mime: str
    size_bytes: int
    sha256: str


def store_document(
    media_dir: Path,
    farm_id: uuid.UUID,
    stream: BinaryIO,
    content_type: str | None,
    max_bytes: int,
) -> StoredDoc:
    head = stream.read(_CHUNK)
    if not head:
        raise AppError("validation_error", 422, {"file": "compliance.file_required"})
    found = sniff(head)
    declared = (content_type or "").split(";", 1)[0].strip().lower()
    if found is None or (declared not in _UNSPECIFIC and declared not in found.declared):
        raise AppError("validation_error", 422, {"file": "compliance.file_type"})
    folder = media_dir / str(farm_id) / "compliance"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.{found.extension}"
    partial = folder / f"{name}.part"
    digest = hashlib.sha256()
    size = 0
    try:
        with partial.open("wb") as out:
            chunk = head
            while chunk:
                size += len(chunk)
                if size > max_bytes:
                    raise AppError("validation_error", 422, {"file": "compliance.file_too_large"})
                digest.update(chunk)
                out.write(chunk)
                chunk = stream.read(_CHUNK)
        os.replace(partial, folder / name)
    finally:
        partial.unlink(missing_ok=True)
    return StoredDoc(
        relative_path=f"{farm_id}/compliance/{name}",
        mime=found.mime,
        size_bytes=size,
        sha256=digest.hexdigest(),
    )
