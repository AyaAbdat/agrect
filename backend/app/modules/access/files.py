"""Person photos and farm logos: JPEG, PNG or WEBP read by magic bytes, at most 5 MiB."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import BinaryIO

from app.core.errors import AppError
from app.modules.compliance.files import sniff

IMAGE_MAX_BYTES = 5 * 1024 * 1024
_CHUNK = 1024 * 1024
_UNSPECIFIC = frozenset({"", "application/octet-stream", "binary/octet-stream"})


def store_image(
    media_dir: Path, folder: str, stream: BinaryIO, content_type: str | None
) -> tuple[str, str]:
    """Save the image under media_dir/folder; return (relative path, mime)."""
    head = stream.read(_CHUNK)
    if not head:
        raise AppError("validation_error", 422, {"file": "image.file_required"})
    found = sniff(head)
    declared = (content_type or "").split(";", 1)[0].strip().lower()
    if (
        found is None
        or found.extension == "pdf"
        or (declared not in _UNSPECIFIC and declared not in found.declared)
    ):
        raise AppError("validation_error", 422, {"file": "image.file_type"})
    target = media_dir / folder
    target.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.{found.extension}"
    partial = target / f"{name}.part"
    size = 0
    try:
        with partial.open("wb") as out:
            chunk = head
            while chunk:
                size += len(chunk)
                if size > IMAGE_MAX_BYTES:
                    raise AppError("validation_error", 422, {"file": "image.file_too_large"})
                out.write(chunk)
                chunk = stream.read(_CHUNK)
        os.replace(partial, target / name)
    finally:
        partial.unlink(missing_ok=True)
    return f"{folder}/{name}", found.mime


def image_path(media_dir: Path, relative_path: str) -> Path:
    root = media_dir.resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise AppError("image.not_found", 404)
    return path


def remove_image(media_dir: Path, relative_path: str | None) -> None:
    if relative_path is None:
        return
    root = media_dir.resolve()
    path = (root / relative_path).resolve()
    if path.is_relative_to(root):
        path.unlink(missing_ok=True)
