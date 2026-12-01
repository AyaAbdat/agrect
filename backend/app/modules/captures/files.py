"""Capture files: format check by magic bytes and storage under settings.media_dir.

The client's file name never reaches a path: stored names are server-generated
UUIDs under a folder per farm. The format read from the file's first bytes
decides; a specific declared Content-Type that contradicts it is refused (D-102).
"""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.errors import AppError
from app.modules.captures.models import CaptureKind

_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class FileFormat:
    kind: CaptureKind
    extension: str
    mime: str
    declared: frozenset[str]


_JPEG = FileFormat(
    CaptureKind.photo, "jpg", "image/jpeg", frozenset({"image/jpeg", "image/jpg", "image/pjpeg"})
)
_PNG = FileFormat(CaptureKind.photo, "png", "image/png", frozenset({"image/png"}))
_WEBP = FileFormat(CaptureKind.photo, "webp", "image/webp", frozenset({"image/webp"}))
_HEIC = FileFormat(
    CaptureKind.photo,
    "heic",
    "image/heic",
    frozenset({"image/heic", "image/heif", "image/heic-sequence", "image/heif-sequence"}),
)
_WEBM = FileFormat(CaptureKind.voice, "webm", "audio/webm", frozenset({"audio/webm", "video/webm"}))
_OGG = FileFormat(
    CaptureKind.voice, "ogg", "audio/ogg", frozenset({"audio/ogg", "audio/opus", "application/ogg"})
)
_MP4 = FileFormat(
    CaptureKind.voice,
    "m4a",
    "audio/mp4",
    frozenset({"audio/mp4", "audio/m4a", "audio/x-m4a", "video/mp4"}),
)
_MPEG = FileFormat(CaptureKind.voice, "mp3", "audio/mpeg", frozenset({"audio/mpeg", "audio/mp3"}))

# ISO base media "ftyp" major brands (ISO/IEC 14496-12, ISO/IEC 23008-12).
_HEIC_BRANDS = frozenset(
    {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"msf1"}
)
_MP4_BRANDS = frozenset(
    {b"M4A ", b"M4B ", b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"dash"}
)


def sniff(head: bytes) -> FileFormat | None:
    """The format named by a file's first bytes, or None when it is not one we accept."""
    if head.startswith(b"\xff\xd8\xff"):
        return _JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return _PNG
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return _WEBP
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in _HEIC_BRANDS:
            return _HEIC
        if brand in _MP4_BRANDS:
            return _MP4
        return None
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return _WEBM
    if head.startswith(b"OggS"):
        return _OGG
    if head.startswith(b"ID3"):
        return _MPEG
    # MPEG audio frame sync: 11 set bits, then a layer other than "reserved".
    if len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0 and head[1] & 0x06:
        return _MPEG
    return None


# Declared types that say nothing about the format: the magic bytes alone decide.
_UNSPECIFIC_TYPES = frozenset({"", "application/octet-stream"})


def declared_type_ok(found: FileFormat, content_type: str | None) -> bool:
    """True when the declared type is unspecific or names the detected format."""
    declared = _declared_type(content_type)
    return declared in _UNSPECIFIC_TYPES or declared in found.declared


def _declared_type(content_type: str | None) -> str:
    if content_type is None:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


@dataclass(frozen=True)
class StoredFile:
    relative_path: str
    mime: str
    size_bytes: int
    sha256: str


def media_path(media_dir: Path, relative_path: str) -> Path:
    """The stored file for a row's file_path; refuses anything outside media_dir."""
    root = media_dir.resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise AppError("capture.file_not_found", 404)
    return path


def store_upload(
    media_dir: Path,
    farm_id: uuid.UUID,
    kind: CaptureKind,
    stream: BinaryIO,
    content_type: str | None,
    max_bytes: int,
) -> StoredFile:
    """Check the upload (≤ max_bytes; magic bytes give the format, which must match the kind
    and any specific declared type) and save it."""
    head = stream.read(_CHUNK_BYTES)
    if not head:
        raise AppError("validation_error", 422, {"file": "capture.file_required"})
    found = sniff(head)
    if found is None or found.kind != kind or not declared_type_ok(found, content_type):
        raise AppError("validation_error", 422, {"file": "capture.file_type"})
    folder = media_dir / str(farm_id)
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
                    raise AppError("validation_error", 422, {"file": "capture.file_too_large"})
                digest.update(chunk)
                out.write(chunk)
                chunk = stream.read(_CHUNK_BYTES)
        os.replace(partial, folder / name)
    finally:
        partial.unlink(missing_ok=True)
    return StoredFile(
        relative_path=f"{farm_id}/{name}",
        mime=found.mime,
        size_bytes=size,
        sha256=digest.hexdigest(),
    )


def remove_file(media_dir: Path, relative_path: str | None) -> None:
    if relative_path is None:
        return
    media_path(media_dir, relative_path).unlink(missing_ok=True)
