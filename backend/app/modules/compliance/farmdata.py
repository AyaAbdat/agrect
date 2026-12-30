"""Water permits (D-117), farm map features (D-118), certificate files (D-119) and the
audit pack summary and attachments zip (D-120)."""

from __future__ import annotations

import csv
import io
import json
import uuid
import zipfile
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.seasons import DEFAULT_START, bounds, label_of
from app.modules.captures.files import media_path, remove_file
from app.modules.compliance.files import store_document
from app.modules.compliance.models import (
    FEATURE_KINDS,
    ComplianceRecord,
    FarmFeature,
    WaterPermit,
)
from app.modules.compliance.schemas import (
    AuditPackOut,
    AuditQualificationOut,
    AuditReadinessOut,
    FeatureIn,
    FeatureListOut,
    FeatureOut,
    FeaturePatch,
    PermitPatch,
    WaterSourceRowOut,
    WaterSourcesOut,
)
from app.modules.compliance.service import _require_if_match, _today
from app.modules.farms.models import Farm
from app.modules.labour.models import Worker
from app.modules.people.models import Qualification
from app.modules.records.service import fertiliser_records, spray_records
from app.modules.registry.models import Block
from app.modules.registry.service import polygon_area_ha
from app.modules.soilwater.models import IrrigationEvent
from app.modules.station.models import Pump, PumpBlock, WaterSource

# --- shared file handling -------------------------------------------------------------


def _attach(row: object, farm: Farm, stream: BinaryIO, content_type: str | None) -> str | None:
    """Store a new file on ``row`` (file_path, mime, bytes, sha256); returns the old path."""
    stored = store_document(
        get_settings().media_dir, farm.id, stream, content_type, get_settings().capture_max_bytes
    )
    old = row.file_path  # type: ignore[attr-defined]
    row.file_path, row.mime = stored.relative_path, stored.mime  # type: ignore[attr-defined]
    row.bytes, row.sha256 = stored.size_bytes, stored.sha256  # type: ignore[attr-defined]
    row.version += 1  # type: ignore[attr-defined]
    return old


def _detach(row: object) -> str | None:
    old = row.file_path  # type: ignore[attr-defined]
    if old is None:
        return None
    row.file_path = row.mime = row.bytes = row.sha256 = None  # type: ignore[attr-defined]
    row.version += 1  # type: ignore[attr-defined]
    return old


def _served(row: object, prefix: str) -> tuple[Path, str, str]:
    if row.file_path is None or row.mime is None:  # type: ignore[attr-defined]
        raise AppError("compliance.file_not_found", 404)
    path = media_path(get_settings().media_dir, row.file_path)  # type: ignore[attr-defined]
    if not path.is_file():
        raise AppError("compliance.file_not_found", 404)
    return path, row.mime, f"{prefix}{path.suffix}"  # type: ignore[attr-defined]


# --- water permits --------------------------------------------------------------------


def _period(per: str | None, today: date) -> tuple[date, date] | None:
    """Year = calendar year to date; season = this farm season to date (D-142); month =
    calendar month to date."""
    if per == "year":
        return date(today.year, 1, 1), today
    if per == "season":
        return bounds(label_of(today, DEFAULT_START), DEFAULT_START)[0], today
    if per == "month":
        return today.replace(day=1), today
    return None


def _fed_blocks(db: Session, farm: Farm, source_id: uuid.UUID) -> tuple[set[uuid.UUID], int]:
    pumps = list(
        db.scalars(
            select(Pump).where(Pump.farm_id == farm.id, Pump.water_source_id == source_id)
        ).all()
    )
    if any(pump.serves_all_blocks for pump in pumps):
        ids = set(db.scalars(select(Block.id).where(Block.farm_id == farm.id)).all())
        return ids, len(pumps)
    if not pumps:
        return set(), 0
    ids = set(
        db.scalars(
            select(PumpBlock.block_id).where(PumpBlock.pump_id.in_([p.id for p in pumps]))
        ).all()
    )
    return ids, len(pumps)


def _used_m3(db: Session, farm: Farm, blocks: set[uuid.UUID], span: tuple[date, date]) -> Decimal:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(farm.timezone)
    start = datetime.combine(span[0], datetime.min.time(), tz)
    end = datetime.combine(span[1], datetime.max.time(), tz)
    total = db.scalar(
        select(func.coalesce(func.sum(IrrigationEvent.volume_m3), 0)).where(
            IrrigationEvent.block_id.in_(blocks),
            IrrigationEvent.start_at >= start,
            IrrigationEvent.start_at <= end,
        )
    )
    return Decimal(total or 0)


def _source_or_404(db: Session, farm: Farm, source_id: uuid.UUID) -> WaterSource:
    row = db.get(WaterSource, source_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("water_source.not_found", 404)
    return row


def _permit(db: Session, farm: Farm, source: WaterSource) -> WaterPermit:
    row = db.get(WaterPermit, source.id)
    if row is None:
        row = WaterPermit(water_source_id=source.id, farm_id=farm.id, version=1)
        db.add(row)
        db.flush()
    return row


def _source_out(db: Session, farm: Farm, source: WaterSource, today: date) -> WaterSourceRowOut:
    permit = db.get(WaterPermit, source.id)
    blocks, pumps = _fed_blocks(db, farm, source.id)
    per = permit.allowed_per if permit else None
    span = _period(per, today)
    used = _used_m3(db, farm, blocks, span) if span is not None and blocks else None
    allowed = permit.allowed_m3 if permit else None
    expires = permit.permit_expires_on if permit else None
    names = (
        sorted(db.scalars(select(Block.name).where(Block.id.in_(blocks))).all()) if blocks else []
    )
    kind = source.kind.value if hasattr(source.kind, "value") else str(source.kind)
    return WaterSourceRowOut(
        id=source.id,
        name=source.name,
        kind=kind,
        ec_ds_m=source.ec_ds_m,
        permit_needed=permit.permit_needed if permit else None,
        permit_expires_on=expires,
        expires_in_days=None if expires is None else (expires - today).days,
        allowed_m3=allowed,
        allowed_per=per,
        conditions=permit.conditions if permit else None,
        has_file=bool(permit and permit.file_path),
        mime=permit.mime if permit else None,
        period_from=None if span is None else span[0],
        period_to=None if span is None else span[1],
        used_m3=used,
        left_m3=None if used is None or allowed is None else allowed - used,
        blocks=names,
        pumps=pumps,
        version=permit.version if permit else 0,
    )


def list_water(db: Session, farm: Farm) -> WaterSourcesOut:
    today = _today(farm)
    sources = db.scalars(
        select(WaterSource).where(WaterSource.farm_id == farm.id).order_by(WaterSource.name)
    ).all()
    analyses = db.scalar(
        select(func.count()).where(
            ComplianceRecord.farm_id == farm.id,
            ComplianceRecord.record_type == "lab_analysis",
            ComplianceRecord.kind == "water",
        )
    )
    return WaterSourcesOut(
        today=today,
        sources=[_source_out(db, farm, s, today) for s in sources],
        water_analyses=int(analyses or 0),
    )


def update_permit(
    db: Session, farm: Farm, source_id: uuid.UUID, body: PermitPatch, if_match: str | None
) -> WaterSourceRowOut:
    source = _source_or_404(db, farm, source_id)
    existing = db.get(WaterPermit, source.id)
    _require_if_match(existing.version if existing else 0, if_match)
    if body.allowed_m3 is not None and body.allowed_m3 < 0:
        raise AppError("validation_error", 422, {"allowed_m3": "water.allowed_negative"})
    row = _permit(db, farm, source)
    changed = existing is None
    for field in ("permit_needed", "permit_expires_on", "allowed_m3", "allowed_per", "conditions"):
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        if isinstance(value, str):
            value = value.strip() or None
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    if changed and existing is not None:
        row.version += 1
    row.updated_at = datetime.now(UTC)
    db.commit()
    return _source_out(db, farm, source, _today(farm))


def put_permit_file(
    db: Session,
    farm: Farm,
    source_id: uuid.UUID,
    stream: BinaryIO,
    content_type: str | None,
    if_match: str | None,
) -> WaterSourceRowOut:
    source = _source_or_404(db, farm, source_id)
    existing = db.get(WaterPermit, source.id)
    _require_if_match(existing.version if existing else 0, if_match)
    row = _permit(db, farm, source)
    if existing is None:
        row.version = 0
    old = _attach(row, farm, stream, content_type)
    db.commit()
    remove_file(get_settings().media_dir, old)
    return _source_out(db, farm, source, _today(farm))


def permit_file(db: Session, farm: Farm, source_id: uuid.UUID) -> tuple[Path, str, str]:
    source = _source_or_404(db, farm, source_id)
    row = db.get(WaterPermit, source.id)
    if row is None:
        raise AppError("compliance.file_not_found", 404)
    return _served(row, f"permit-{source.id}")


def delete_permit_file(
    db: Session, farm: Farm, source_id: uuid.UUID, if_match: str | None
) -> WaterSourceRowOut:
    source = _source_or_404(db, farm, source_id)
    row = db.get(WaterPermit, source.id)
    if row is None:
        raise AppError("compliance.file_not_found", 404)
    _require_if_match(row.version, if_match)
    old = _detach(row)
    db.commit()
    remove_file(get_settings().media_dir, old)
    return _source_out(db, farm, source, _today(farm))


# --- farm map features ------------------------------------------------------------------


def _feature_rows(db: Session, farm: Farm, ids: list[uuid.UUID] | None = None) -> list[FeatureOut]:
    stmt = select(FarmFeature, func.ST_AsGeoJSON(FarmFeature.geom)).where(
        FarmFeature.farm_id == farm.id
    )
    if ids is not None:
        stmt = stmt.where(FarmFeature.id.in_(ids))
    rows = db.execute(stmt.order_by(FarmFeature.kind, FarmFeature.name, FarmFeature.id)).all()
    return [
        FeatureOut(
            id=row.id,
            kind=row.kind,
            name=row.name,
            geometry=json.loads(geo),
            area_ha=row.area_ha,
            notes=row.notes,
            has_file=row.file_path is not None,
            mime=row.mime,
            version=row.version,
        )
        for row, geo in rows
    ]


def list_features(db: Session, farm: Farm) -> FeatureListOut:
    features = _feature_rows(db, farm)
    counts = Counter(f.kind for f in features)
    return FeatureListOut(counts={k: counts.get(k, 0) for k in FEATURE_KINDS}, features=features)


def _point_ok(geometry: dict) -> bool:
    coords = geometry.get("coordinates")
    return (
        isinstance(coords, list)
        and len(coords) == 2
        and all(isinstance(c, int | float) for c in coords)
        and -180 <= coords[0] <= 180
        and -90 <= coords[1] <= 90
    )


def create_feature(db: Session, farm: Farm, body: FeatureIn) -> FeatureOut:
    errors: dict[str, str] = {}
    if body.kind not in FEATURE_KINDS:
        errors["kind"] = "feature.kind_required"
    shape = body.geometry.get("type")
    area: Decimal | None = None
    if shape == "Point":
        if not _point_ok(body.geometry):
            errors["geometry"] = "feature.geometry_invalid"
    elif shape == "Polygon":
        area = polygon_area_ha(db, body.geometry)
        if area is None:
            errors["geometry"] = "feature.geometry_invalid"
    else:
        errors["geometry"] = "feature.geometry_invalid"
    if errors:
        raise AppError("validation_error", 422, errors)
    row = FarmFeature(
        farm_id=farm.id,
        kind=body.kind,
        name=(body.name or "").strip() or None,
        geom=func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(body.geometry)), 4326),
        area_ha=area,
        notes=(body.notes or "").strip() or None,
    )
    db.add(row)
    db.commit()
    return _feature_rows(db, farm, [row.id])[0]


def _feature_or_404(db: Session, farm: Farm, feature_id: uuid.UUID) -> FarmFeature:
    row = db.get(FarmFeature, feature_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("feature.not_found", 404)
    return row


def update_feature(
    db: Session, farm: Farm, feature_id: uuid.UUID, body: FeaturePatch, if_match: str | None
) -> FeatureOut:
    row = _feature_or_404(db, farm, feature_id)
    _require_if_match(row.version, if_match)
    if body.kind is not None and body.kind not in FEATURE_KINDS:
        raise AppError("validation_error", 422, {"kind": "feature.kind_required"})
    changed = False
    for field in ("kind", "name", "notes"):
        if field not in body.model_fields_set:
            continue
        value = getattr(body, field)
        value = (value or "").strip() or None if field != "kind" else value
        if field == "kind" and value is None:
            continue
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
    db.commit()
    return _feature_rows(db, farm, [row.id])[0]


def delete_feature(db: Session, farm: Farm, feature_id: uuid.UUID, if_match: str | None) -> None:
    row = _feature_or_404(db, farm, feature_id)
    _require_if_match(row.version, if_match)
    path = row.file_path
    db.delete(row)
    db.commit()
    remove_file(get_settings().media_dir, path)


def put_feature_file(
    db: Session,
    farm: Farm,
    feature_id: uuid.UUID,
    stream: BinaryIO,
    content_type: str | None,
    if_match: str | None,
) -> FeatureOut:
    row = _feature_or_404(db, farm, feature_id)
    _require_if_match(row.version, if_match)
    old = _attach(row, farm, stream, content_type)
    db.commit()
    remove_file(get_settings().media_dir, old)
    return _feature_rows(db, farm, [row.id])[0]


def feature_file(db: Session, farm: Farm, feature_id: uuid.UUID) -> tuple[Path, str, str]:
    return _served(_feature_or_404(db, farm, feature_id), f"feature-{feature_id}")


# --- qualification certificates -----------------------------------------------------------


def _qualification_or_404(db: Session, farm: Farm, qual_id: uuid.UUID) -> Qualification:
    row = db.get(Qualification, qual_id)
    if row is None or row.farm_id != farm.id:
        raise AppError("qualification.not_found", 404)
    return row


def put_certificate(
    db: Session,
    farm: Farm,
    qual_id: uuid.UUID,
    stream: BinaryIO,
    content_type: str | None,
    if_match: str | None,
) -> Qualification:
    row = _qualification_or_404(db, farm, qual_id)
    _require_if_match(row.version, if_match)
    old = _attach(row, farm, stream, content_type)
    row.updated_at = datetime.now(UTC)
    db.commit()
    remove_file(get_settings().media_dir, old)
    return row


def delete_certificate(
    db: Session, farm: Farm, qual_id: uuid.UUID, if_match: str | None
) -> Qualification:
    row = _qualification_or_404(db, farm, qual_id)
    _require_if_match(row.version, if_match)
    old = _detach(row)
    row.updated_at = datetime.now(UTC)
    db.commit()
    remove_file(get_settings().media_dir, old)
    return row


def certificate_file(db: Session, farm: Farm, qual_id: uuid.UUID) -> tuple[Path, str, str]:
    return _served(_qualification_or_404(db, farm, qual_id), f"certificate-{qual_id}")


# --- audit pack -------------------------------------------------------------------------------


def _season_range(farm: Farm, season: int) -> tuple[date, date]:
    """The pack covers one farm season (the default Sep–Aug one, D-142), up to today."""
    today = _today(farm)
    if season < 2000 or season > label_of(today, DEFAULT_START) + 1:
        raise AppError("validation_error", 422, {"season": "audit.season_invalid"})
    first, last = bounds(season, DEFAULT_START)
    return first, min(last, today)


def _qualifications(db: Session, farm: Farm, today: date) -> list[AuditQualificationOut]:
    rows = db.execute(
        select(Qualification, Worker.name)
        .join(Worker, Worker.id == Qualification.worker_id)
        .where(Qualification.farm_id == farm.id)
        .order_by(Worker.name, Qualification.kind)
    ).all()
    return [
        AuditQualificationOut(
            id=q.id,
            worker_name=name,
            kind=q.kind,
            title=q.title,
            obtained_on=q.obtained_on,
            expires_on=q.expires_on,
            valid=q.obtained_on <= today and (q.expires_on is None or q.expires_on >= today),
            has_file=q.file_path is not None,
        )
        for q, name in rows
    ]


def audit_pack(db: Session, farm: Farm, season: int) -> AuditPackOut:
    start, end = _season_range(farm, season)
    today = _today(farm)
    spray = spray_records(db, farm, start, end, None)
    fert = fertiliser_records(db, farm, start, end, None)
    records = [*spray.records, *fert.records]
    compliance = list(
        db.scalars(select(ComplianceRecord).where(ComplianceRecord.farm_id == farm.id)).all()
    )
    quals = _qualifications(db, farm, today)
    permits = list(db.scalars(select(WaterPermit).where(WaterPermit.farm_id == farm.id)).all())
    features = db.scalar(
        select(func.count()).where(
            FarmFeature.farm_id == farm.id, FarmFeature.file_path.isnot(None)
        )
    )
    files = (
        sum(1 for r in compliance if r.file_path)
        + sum(1 for q in quals if q.has_file)
        + sum(1 for p in permits if p.file_path)
        + int(features or 0)
    )
    return AuditPackOut(
        farm_name=farm.name,
        season=season,
        date_from=start,
        date_to=end,
        generated_on=today,
        readiness=AuditReadinessOut(
            records_incomplete=sum(1 for r in records if r.status == "incomplete"),
            records_total=len(records),
            documents_expired=sum(
                1
                for r in compliance
                if r.record_type == "document" and r.due_on is not None and r.due_on < today
            ),
            qualifications_expired=sum(1 for q in quals if not q.valid),
            permits_expired=sum(
                1 for p in permits if p.permit_expires_on and p.permit_expires_on < today
            ),
            equipment_failed=sum(
                1 for r in compliance if r.record_type == "equipment_check" and r.result == "fail"
            ),
            analyses=sum(1 for r in compliance if r.record_type == "lab_analysis"),
            files=files,
        ),
        qualifications=quals,
    )


def _safe(text_value: str) -> str:
    keep = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in text_value).strip()
    return (keep or "file")[:60]


def audit_zip(db: Session, farm: Farm, season: int) -> tuple[bytes, str]:
    """Every attached file (documents, lab analyses, equipment checks, certificates, water
    permits, farm map features) in folders, with a contents.csv index."""
    _season_range(farm, season)
    media = get_settings().media_dir
    entries: list[tuple[str, str, str, Path]] = []  # folder, title, date, path
    for row in db.scalars(
        select(ComplianceRecord).where(
            ComplianceRecord.farm_id == farm.id, ComplianceRecord.file_path.isnot(None)
        )
    ).all():
        folder = {
            "document": "documents",
            "lab_analysis": "lab-analyses",
            "equipment_check": "equipment-checks",
        }[row.record_type]
        when = row.record_date.isoformat() if row.record_date else ""
        entries.append((folder, row.title, when, media_path(media, row.file_path)))
    for q, name in db.execute(
        select(Qualification, Worker.name)
        .join(Worker, Worker.id == Qualification.worker_id)
        .where(Qualification.farm_id == farm.id, Qualification.file_path.isnot(None))
    ).all():
        title = f"{name} - {q.title or q.kind}"
        entries.append(
            ("certificates", title, q.obtained_on.isoformat(), media_path(media, q.file_path))
        )
    for permit, source_name in db.execute(
        select(WaterPermit, WaterSource.name)
        .join(WaterSource, WaterSource.id == WaterPermit.water_source_id)
        .where(WaterPermit.farm_id == farm.id, WaterPermit.file_path.isnot(None))
    ).all():
        when = permit.permit_expires_on.isoformat() if permit.permit_expires_on else ""
        entries.append(("water-permits", source_name, when, media_path(media, permit.file_path)))
    for feature in db.scalars(
        select(FarmFeature).where(FarmFeature.farm_id == farm.id, FarmFeature.file_path.isnot(None))
    ).all():
        entries.append(
            ("farm-map", feature.name or feature.kind, "", media_path(media, feature.file_path))
        )
    buffer = io.BytesIO()
    index = io.StringIO()
    writer = csv.writer(index)
    writer.writerow(["folder", "file", "title", "date"])
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, title, when, path in entries:
            if not path.is_file():
                continue
            base = f"{folder}/{_safe(title)}"
            name, n = f"{base}{path.suffix}", 1
            while name in used:
                n += 1
                name = f"{base}-{n}{path.suffix}"
            used.add(name)
            archive.write(path, name)
            writer.writerow([folder, name, title, when])
        archive.writestr("contents.csv", index.getvalue().encode("utf-8-sig"))
    return buffer.getvalue(), f"audit-{season}-attachments.zip"
