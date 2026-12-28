"""Cuts log of perennial forage blocks (D-134)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import doneby
from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.catalog.models import Crop, CropGroup
from app.modules.forage.models import ForageCut
from app.modules.forage.schemas import ForageCutIn, ForageCutListOut, ForageCutOut
from app.modules.registry.models import Block, Planting, RecordVersion

_ENTITY = "forage_cut"
_FIELDS = ("date", "notes", "done_by_worker_id")


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    if if_match.strip().strip('"') != str(version):
        raise AppError("conflict.version", 409)


def _out(row: ForageCut) -> ForageCutOut:
    return ForageCutOut(
        id=row.id,
        block_id=row.block_id,
        date=row.date,
        notes=row.notes,
        done_by=doneby.out_row(row, row.user_id),
        version=row.version,
    )


def _cut_or_404(db: Session, block: Block, cut_id: uuid.UUID) -> ForageCut:
    row = db.get(ForageCut, cut_id)
    if row is None or row.block_id != block.id or row.farm_id != block.farm_id:
        raise AppError("forage_cut.not_found", 404)
    return row


def _is_perennial_forage(db: Session, block: Block) -> bool:
    crop = db.get(Crop, block.crop_id) if block.crop_id is not None else None
    if crop is None or crop.crop_group != CropGroup.forage:
        return False
    cycle = db.scalar(
        select(Planting.forage_cycle)
        .where(Planting.block_id == block.id)
        .order_by(Planting.sort, Planting.id)
        .limit(1)
    )
    return cycle == "perennial"


def _check_date(block: Block, value: date) -> None:
    today = datetime.now(UTC).astimezone(ZoneInfo(block.farm.timezone)).date()
    if value > today:
        raise AppError("validation_error", 422, {"date": "forage_cut.date_in_future"})


def _clean(notes: str | None) -> str | None:
    return None if notes is None or notes.strip() == "" else notes.strip()


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def _add_history(
    db: Session, row: ForageCut, user: AppUser, diff: dict[str, list[object]], version: int
) -> None:
    db.add(
        RecordVersion(
            farm_id=row.farm_id,
            entity_type=_ENTITY,
            entity_id=row.id,
            version=version,
            changed_fields=list(diff),
            diff=diff,
            user_id=user.id,
            changed_at=datetime.now(UTC),
        )
    )


def list_cuts(db: Session, block: Block) -> ForageCutListOut:
    rows = db.scalars(
        select(ForageCut)
        .where(ForageCut.block_id == block.id, ForageCut.farm_id == block.farm_id)
        .order_by(ForageCut.date.desc(), ForageCut.created_at.desc())
    ).all()
    return ForageCutListOut(cuts=[_out(row) for row in rows])


def create_cut(db: Session, block: Block, user: AppUser, body: ForageCutIn) -> ForageCutOut:
    if not _is_perennial_forage(db, block):
        raise AppError("forage_cut.not_perennial_forage", 422)
    _check_date(block, body.date)
    row = ForageCut(
        farm_id=block.farm_id,
        block_id=block.id,
        date=body.date,
        notes=_clean(body.notes),
        done_by_worker_id=doneby.resolve(db, block.farm_id, user, body.done_by_worker_id),
        user_id=user.id,
        version=1,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row)


def update_cut(
    db: Session,
    block: Block,
    user: AppUser,
    cut_id: uuid.UUID,
    body: ForageCutIn,
    if_match: str | None,
) -> ForageCutOut:
    """Replace the cut; who did it stays as stored unless `done_by_worker_id` is sent."""
    row = _cut_or_404(db, block, cut_id)
    _require_if_match(row.version, if_match)
    _check_date(block, body.date)
    before = {field: getattr(row, field) for field in _FIELDS}
    row.date = body.date
    row.notes = _clean(body.notes)
    if "done_by_worker_id" in body.model_fields_set:
        row.done_by_worker_id = doneby.resolve(db, block.farm_id, user, body.done_by_worker_id)
    diff: dict[str, list[object]] = {
        field: [_text(before[field]), _text(getattr(row, field))]
        for field in _FIELDS
        if before[field] != getattr(row, field)
    }
    row.version += 1
    row.updated_at = datetime.now(UTC)
    _add_history(db, row, user, diff, row.version)
    db.commit()
    db.refresh(row)
    return _out(row)


def delete_cut(
    db: Session, block: Block, user: AppUser, cut_id: uuid.UUID, if_match: str | None
) -> None:
    row = _cut_or_404(db, block, cut_id)
    _require_if_match(row.version, if_match)
    diff: dict[str, list[object]] = {
        field: [_text(getattr(row, field)), None]
        for field in _FIELDS
        if getattr(row, field) is not None
    }
    _add_history(db, row, user, diff, row.version + 1)
    db.delete(row)
    db.commit()
