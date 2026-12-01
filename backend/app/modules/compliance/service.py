"""Compliance registers: documents, lab analyses and equipment checks (D-111)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import BinaryIO
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.captures.files import media_path, remove_file
from app.modules.compliance.files import store_document
from app.modules.compliance.models import RECORD_KINDS, ComplianceRecord
from app.modules.compliance.schemas import RecordListOut, RecordOut, RecordPatch, RecordSummaryOut
from app.modules.farms.models import Farm
from app.modules.registry.models import Block

DUE_SOON_DAYS = 30
_PATCH_FIELDS = (
    "kind",
    "title",
    "block_id",
    "record_date",
    "due_on",
    "result",
    "provider",
    "version_label",
    "notes",
)


def _today(farm: Farm) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _parse_date(value: str | None, field: str) -> date | None:
    value = _clean(value)
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise AppError("validation_error", 422, {field: "compliance.date_invalid"}) from None


def _parse_block(db: Session, farm: Farm, value: str | uuid.UUID | None) -> uuid.UUID | None:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    try:
        block_id = value if isinstance(value, uuid.UUID) else uuid.UUID(value)
    except ValueError:
        raise AppError("block.not_found", 404) from None
    block = db.get(Block, block_id)
    if block is None or block.farm_id != farm.id:
        raise AppError("block.not_found", 404)
    return block_id


def _validate(record_type: str, kind: str | None, title: str | None, result: str | None) -> None:
    errors: dict[str, str] = {}
    if record_type not in RECORD_KINDS:
        errors["record_type"] = "compliance.type_unknown"
    elif kind not in RECORD_KINDS[record_type]:
        errors["kind"] = "compliance.kind_required"
    if title is None:
        errors["title"] = "compliance.title_required"
    if result is not None and (record_type != "equipment_check" or result not in ("pass", "fail")):
        errors["result"] = "compliance.result_invalid"
    if errors:
        raise AppError("validation_error", 422, errors)


def _outs(db: Session, farm: Farm, rows: list[ComplianceRecord]) -> list[RecordOut]:
    today = _today(farm)
    ids = {row.block_id for row in rows if row.block_id}
    names = (
        dict(db.execute(select(Block.id, Block.name).where(Block.id.in_(ids))).all()) if ids else {}
    )
    return [
        RecordOut(
            id=row.id,
            record_type=row.record_type,
            kind=row.kind,
            title=row.title,
            block_id=row.block_id,
            block_name=names.get(row.block_id) if row.block_id else None,
            record_date=row.record_date,
            due_on=row.due_on,
            due_soon=row.due_on is not None
            and today <= row.due_on <= today + timedelta(days=DUE_SOON_DAYS),
            overdue=row.due_on is not None and row.due_on < today,
            result=row.result,
            provider=row.provider,
            version_label=row.version_label,
            notes=row.notes,
            has_file=row.file_path is not None,
            mime=row.mime,
            version=row.version,
        )
        for row in rows
    ]


def list_records(db: Session, farm: Farm, record_type: str) -> RecordListOut:
    if record_type not in RECORD_KINDS:
        raise AppError("validation_error", 422, {"type": "compliance.type_unknown"})
    rows = list(
        db.scalars(
            select(ComplianceRecord)
            .where(ComplianceRecord.farm_id == farm.id, ComplianceRecord.record_type == record_type)
            .order_by(ComplianceRecord.record_date.desc().nulls_last(), ComplianceRecord.title)
        ).all()
    )
    outs = _outs(db, farm, rows)
    return RecordListOut(
        summary=RecordSummaryOut(
            count=len(outs),
            due_30d=sum(1 for row in outs if row.due_soon),
            overdue=sum(1 for row in outs if row.overdue),
            failed=sum(1 for row in outs if row.result == "fail"),
        ),
        records=outs,
    )


def create_record(
    db: Session,
    farm: Farm,
    *,
    record_type: str | None,
    kind: str | None,
    title: str | None,
    block_id: str | None,
    record_date: str | None,
    due_on: str | None,
    result: str | None,
    provider: str | None,
    version_label: str | None,
    notes: str | None,
    file: BinaryIO | None,
    content_type: str | None,
) -> RecordOut:
    rtype = _clean(record_type) or ""
    clean_title = _clean(title)
    clean_result = _clean(result)
    _validate(rtype, _clean(kind), clean_title, clean_result)
    row = ComplianceRecord(
        id=uuid.uuid4(),
        farm_id=farm.id,
        record_type=rtype,
        kind=_clean(kind) or "",
        title=(clean_title or "")[:200],
        block_id=_parse_block(db, farm, block_id),
        record_date=_parse_date(record_date, "record_date"),
        due_on=_parse_date(due_on, "due_on"),
        result=clean_result,
        provider=(_clean(provider) or None),
        version_label=_clean(version_label),
        notes=_clean(notes),
    )
    stored = None
    if file is not None:
        stored = store_document(
            get_settings().media_dir, farm.id, file, content_type, get_settings().capture_max_bytes
        )
        row.file_path, row.mime = stored.relative_path, stored.mime
        row.bytes, row.sha256 = stored.size_bytes, stored.sha256
    try:
        db.add(row)
        db.commit()
    except Exception:
        if stored is not None:
            remove_file(get_settings().media_dir, stored.relative_path)
        raise
    return _outs(db, farm, [row])[0]


def _record_or_404(db: Session, farm: Farm, record_id: uuid.UUID) -> ComplianceRecord:
    row = db.get(ComplianceRecord, record_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("compliance.not_found", 404)
    return row


def update_record(
    db: Session, farm: Farm, record_id: uuid.UUID, body: RecordPatch, if_match: str | None
) -> RecordOut:
    row = _record_or_404(db, farm, record_id)
    _require_if_match(row.version, if_match)
    values = {field: getattr(row, field) for field in _PATCH_FIELDS}
    for field in _PATCH_FIELDS:
        if field in body.model_fields_set:
            value = getattr(body, field)
            values[field] = _clean(value) if isinstance(value, str) else value
    if "block_id" in body.model_fields_set:
        values["block_id"] = _parse_block(db, farm, body.block_id)
    _validate(row.record_type, values["kind"], values["title"], values["result"])
    changed = False
    for field, value in values.items():
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
    db.commit()
    return _outs(db, farm, [row])[0]


def delete_record(db: Session, farm: Farm, record_id: uuid.UUID, if_match: str | None) -> None:
    row = _record_or_404(db, farm, record_id)
    _require_if_match(row.version, if_match)
    path = row.file_path
    db.delete(row)
    db.commit()
    remove_file(get_settings().media_dir, path)


def record_file(db: Session, farm: Farm, record_id: uuid.UUID) -> tuple[Path, str, str]:
    row = _record_or_404(db, farm, record_id)
    if row.file_path is None or row.mime is None:
        raise AppError("compliance.file_not_found", 404)
    path = media_path(get_settings().media_dir, row.file_path)
    if not path.is_file():
        raise AppError("compliance.file_not_found", 404)
    return path, row.mime, f"record-{row.id}{path.suffix}"
