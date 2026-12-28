"""Quick capture: save, list, review and delete field notes (D-098).

Photo and voice notes start pending review; text notes start reviewed. Files live
under settings.media_dir and are served only through the authenticated file endpoint.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import access, doneby
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.captures.files import media_path, remove_file, store_upload
from app.modules.captures.models import (
    Capture,
    CaptureCategory,
    CaptureKind,
    CaptureReviewStatus,
)
from app.modules.captures.schemas import CaptureListOut, CaptureOut, CapturePatch
from app.modules.farms.models import Farm
from app.modules.registry.models import Block, BlockStatus


def _media_dir() -> Path:
    return get_settings().media_dir


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _parse_enum[E: (CaptureKind, CaptureCategory)](enum_cls: type[E], raw: str | None) -> E | None:
    cleaned = _clean(raw)
    if cleaned is None:
        return None
    try:
        return enum_cls(cleaned)
    except ValueError:
        return None


def _parse_block_id(raw: str | None) -> uuid.UUID | None:
    cleaned = _clean(raw)
    if cleaned is None:
        return None
    try:
        return uuid.UUID(cleaned)
    except ValueError:
        raise AppError("validation_error", 422, {"block_id": "uuid_parsing"}) from None


def _farm_block_id(db: Session, farm: Farm, block_id: uuid.UUID | None) -> uuid.UUID | None:
    if block_id is None:
        return None
    block = db.get(Block, block_id)
    if block is None or block.farm_id != farm.id:
        raise AppError("block.not_found", 404)
    return block.id


def _number(raw: str | None, low: int, high: int, places: str) -> Decimal | None:
    """The number rounded to the stored places; None when it is not one within the range."""
    try:
        value = Decimal(raw or "")
    except InvalidOperation:
        return None
    if not value.is_finite() or not low <= value <= high:
        return None
    return value.quantize(Decimal(places))


def _parse_location(
    lat: str | None, lon: str | None, accuracy_m: str | None, errors: dict[str, str]
) -> tuple[Decimal, Decimal, Decimal | None] | None:
    """The point the person added (D-135), or None; problems go into errors."""
    lat, lon, accuracy_m = _clean(lat), _clean(lon), _clean(accuracy_m)
    if lat is None and lon is None and accuracy_m is None:
        return None
    if lat is None or lon is None:
        errors["lat" if lat is None else "lon"] = "capture.location_incomplete"
        return None
    lat_value = _number(lat, -90, 90, "0.000001")
    lon_value = _number(lon, -180, 180, "0.000001")
    accuracy = None if accuracy_m is None else _number(accuracy_m, 0, 100_000_000, "0.1")
    if lat_value is None:
        errors["lat"] = "capture.lat_out_of_range"
    if lon_value is None:
        errors["lon"] = "capture.lon_out_of_range"
    if accuracy_m is not None and accuracy is None:
        errors["accuracy_m"] = "capture.accuracy_invalid"
    if lat_value is None or lon_value is None:
        return None
    return lat_value, lon_value, accuracy


def _block_at(db: Session, farm: Farm, lat: Decimal, lon: Decimal) -> uuid.UUID | None:
    """The farm's block whose outline contains the point (pivot circles have one too).

    Only blocks the person may see, never an archived one; the smallest when two overlap.
    """
    point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
    ids = db.scalars(
        select(Block.id)
        .where(
            Block.farm_id == farm.id,
            Block.status != BlockStatus.archived,
            func.ST_Contains(Block.outline, point),
        )
        .order_by(func.ST_Area(Block.outline), Block.id)
    ).all()
    return next(iter(access.visible_block_filter(list(ids))), None)


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    token = if_match.strip()
    if token.startswith("W/"):
        token = token[2:]
    try:
        presented = int(token.strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _check_genset(
    db: Session, farm: Farm, category: CaptureCategory | None, block_id: uuid.UUID | None
) -> None:
    """genset_problem only on a pivot block whose pivot has a linked genset (D-128)."""
    if category != CaptureCategory.genset_problem:
        return
    from app.modules.pivots.models import Pivot

    genset = None
    if block_id is not None:
        genset = db.scalar(
            select(Pivot.genset_machine_id).where(
                Pivot.block_id == block_id, Pivot.farm_id == farm.id
            )
        )
    if genset is None:
        raise AppError("validation_error", 422, {"category": "capture.genset_problem_needs_genset"})


def _evaluate_gensets(db: Session, farm: Farm, *categories: CaptureCategory | None) -> None:
    if CaptureCategory.genset_problem in categories:
        from app.modules.alerts.trigger import schedule_evaluation

        schedule_evaluation(db, farm.id, "capture")


def _shows_location(row: Capture) -> bool:
    """The exact place follows the block: hidden from people who may not see that block."""
    return row.block_id is None or access.sees_block(row.block_id)


def capture_out(row: Capture) -> CaptureOut:
    located = _shows_location(row)
    return CaptureOut(
        id=row.id,
        block_id=row.block_id,
        row=row.row,
        position=row.position,
        lat=row.lat if located else None,
        lon=row.lon if located else None,
        accuracy_m=row.accuracy_m if located else None,
        category=row.category,
        kind=row.kind,
        caption=row.caption,
        review_status=row.review_status,
        has_file=row.file_path is not None,
        mime=row.mime,
        bytes=row.bytes,
        sha256=row.sha256,
        created_by=row.created_by,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
        reviewed_by=row.reviewed_by,
        version=row.version,
        done_by=doneby.out_row(row, row.created_by),
    )


def _capture_or_404(db: Session, farm: Farm, capture_id: uuid.UUID) -> Capture:
    row = db.get(Capture, capture_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("capture.not_found", 404)
    return row


def create_capture(
    db: Session,
    farm: Farm,
    user: AppUser,
    *,
    kind: str | None,
    category: str | None,
    block_id: str | None,
    row: str | None,
    position: str | None,
    lat: str | None = None,
    lon: str | None = None,
    accuracy_m: str | None = None,
    caption: str | None,
    file: BinaryIO | None,
    content_type: str | None,
) -> CaptureOut:
    parsed_kind = _parse_enum(CaptureKind, kind)
    parsed_category = _parse_enum(CaptureCategory, category)
    text_body = _clean(caption)
    errors: dict[str, str] = {}
    if parsed_kind is None:
        errors["kind"] = "capture.kind_required"
    if parsed_category is None:
        errors["category"] = "capture.category_required"
    if parsed_kind == CaptureKind.text:
        if text_body is None:
            errors["caption"] = "capture.text_required"
        if file is not None:
            errors["file"] = "capture.file_type"
    elif parsed_kind is not None and file is None:
        errors["file"] = "capture.file_required"
    location = _parse_location(lat, lon, accuracy_m, errors)
    if errors or parsed_kind is None or parsed_category is None:
        raise AppError("validation_error", 422, errors)
    chosen_block = _farm_block_id(db, farm, _parse_block_id(block_id))
    if chosen_block is None and location is not None:
        chosen_block = _block_at(db, farm, location[0], location[1])
    _check_genset(db, farm, parsed_category, chosen_block)

    stored = None
    if file is not None:
        stored = store_upload(
            _media_dir(),
            farm.id,
            parsed_kind,
            file,
            content_type,
            get_settings().capture_max_bytes,
        )
    # A genset problem stays pending (and alerted) until someone reviews it, text or not.
    is_text = parsed_kind == CaptureKind.text and parsed_category != CaptureCategory.genset_problem
    capture = Capture(
        id=uuid.uuid4(),
        farm_id=farm.id,
        block_id=chosen_block,
        row=_clean(row),
        position=_clean(position),
        lat=None if location is None else location[0],
        lon=None if location is None else location[1],
        accuracy_m=None if location is None else location[2],
        category=parsed_category,
        kind=parsed_kind,
        caption=text_body,
        review_status=CaptureReviewStatus.reviewed if is_text else CaptureReviewStatus.pending,
        file_path=None if stored is None else stored.relative_path,
        mime=None if stored is None else stored.mime,
        bytes=None if stored is None else stored.size_bytes,
        sha256=None if stored is None else stored.sha256,
        created_by=user.id,
        done_by_worker_id=doneby.resolve(db, farm.id, user, None),
        version=1,
    )
    if is_text:
        capture.reviewed_at = datetime.now(UTC)
        capture.reviewed_by = user.id
    db.add(capture)
    _evaluate_gensets(db, farm, parsed_category)
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_file(_media_dir(), capture.file_path)
        raise
    db.refresh(capture)
    return capture_out(capture)


def list_captures(
    db: Session,
    farm: Farm,
    *,
    review_status: CaptureReviewStatus | None,
    block_id: uuid.UUID | None,
    category: CaptureCategory | None,
) -> CaptureListOut:
    stmt = select(Capture).where(Capture.farm_id == farm.id)
    if review_status is not None:
        stmt = stmt.where(Capture.review_status == review_status)
    if block_id is not None:
        stmt = stmt.where(Capture.block_id == block_id)
    if category is not None:
        stmt = stmt.where(Capture.category == category)
    rows = db.scalars(stmt.order_by(Capture.created_at.desc(), Capture.id)).all()
    return CaptureListOut(captures=[capture_out(row) for row in rows])


def capture_file(db: Session, farm: Farm, capture_id: uuid.UUID) -> tuple[Path, str, str]:
    """The stored file, its Content-Type and a download name built from the capture id."""
    row = _capture_or_404(db, farm, capture_id)
    if row.file_path is None or row.mime is None:
        raise AppError("capture.file_not_found", 404)
    path = media_path(_media_dir(), row.file_path)
    if not path.is_file():
        raise AppError("capture.file_not_found", 404)
    return path, row.mime, f"capture-{row.id}{path.suffix}"


def update_capture(
    db: Session,
    farm: Farm,
    user: AppUser,
    capture_id: uuid.UUID,
    body: CapturePatch,
    if_match: str | None,
) -> CaptureOut:
    row = _capture_or_404(db, farm, capture_id)
    _require_if_match(row.version, if_match)
    category_before = row.category
    sent = body.model_fields_set
    if "caption" in sent:
        caption = _clean(body.caption)
        if caption is None and row.kind == CaptureKind.text:
            raise AppError("validation_error", 422, {"caption": "capture.text_required"})
        row.caption = caption
    if "category" in sent:
        if body.category is None:
            raise AppError("validation_error", 422, {"category": "capture.category_required"})
        row.category = body.category
    if "block_id" in sent:
        row.block_id = _farm_block_id(db, farm, body.block_id)
    if "row" in sent:
        row.row = _clean(body.row)
    if "position" in sent:
        row.position = _clean(body.position)
    if body.review_status is not None and row.review_status != CaptureReviewStatus.reviewed:
        row.review_status = CaptureReviewStatus.reviewed
        row.reviewed_at = datetime.now(UTC)
        row.reviewed_by = user.id
    if "category" in sent or "block_id" in sent:
        _check_genset(db, farm, row.category, row.block_id)
    row.version += 1
    _evaluate_gensets(db, farm, category_before, row.category)
    db.commit()
    db.refresh(row)
    return capture_out(row)


def delete_capture(db: Session, farm: Farm, capture_id: uuid.UUID, if_match: str | None) -> None:
    row = _capture_or_404(db, farm, capture_id)
    _require_if_match(row.version, if_match)
    file_path = row.file_path
    _evaluate_gensets(db, farm, row.category)
    db.delete(row)
    db.commit()
    remove_file(_media_dir(), file_path)
