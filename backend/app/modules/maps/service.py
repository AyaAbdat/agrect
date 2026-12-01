"""Block map patches (D-110). Areas come from PostGIS on the geography, as block outlines."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.farms.models import Farm
from app.modules.maps.models import MapPatch
from app.modules.maps.schemas import PatchIn, PatchListOut, PatchOut, PatchPatch, PatchSummaryOut
from app.modules.registry.models import Block
from app.modules.registry.service import polygon_area_ha


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _rows(db: Session, block: Block, layer: str) -> list[tuple[MapPatch, dict]]:
    result = db.execute(
        select(MapPatch, func.ST_AsGeoJSON(MapPatch.geom))
        .where(MapPatch.block_id == block.id, MapPatch.layer == layer)
        .order_by(MapPatch.observed_on.desc(), MapPatch.id)
    ).all()
    return [(row, json.loads(geo)) for row, geo in result]


def _out(row: MapPatch, geometry: dict) -> PatchOut:
    return PatchOut(
        id=row.id,
        layer=row.layer,
        status=row.status,
        geometry=geometry,
        area_ha=row.area_ha,
        observed_on=row.observed_on,
        notes=row.notes,
        version=row.version,
    )


def list_patches(db: Session, block: Block, layer: str) -> PatchListOut:
    rows = _rows(db, block, layer)
    totals = {
        "infested": Decimal(0),
        "controlled": Decimal(0),
        "partial": Decimal(0),
        "not_controlled": Decimal(0),
    }
    for row, _geo in rows:
        totals[row.status] += row.area_ha
    return PatchListOut(
        summary=PatchSummaryOut(
            infested_ha=totals["infested"],
            controlled_ha=totals["controlled"],
            partial_ha=totals["partial"],
            not_controlled_ha=totals["not_controlled"],
        ),
        patches=[_out(row, geo) for row, geo in rows],
    )


def create_patch(db: Session, block: Block, body: PatchIn) -> PatchOut:
    area = polygon_area_ha(db, body.geometry)
    if area is None:
        raise AppError("validation_error", 422, {"geometry": "map_patch.polygon_invalid"})
    farm = db.get(Farm, block.farm_id)
    today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone if farm else "UTC")).date()
    observed = body.observed_on or today
    if observed > today:
        raise AppError("validation_error", 422, {"observed_on": "map_patch.date_in_future"})
    row = MapPatch(
        farm_id=block.farm_id,
        block_id=block.id,
        layer=body.layer,
        status=body.status,
        geom=func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(body.geometry)), 4326),
        area_ha=area,
        observed_on=observed,
        notes=(body.notes or "").strip() or None,
    )
    db.add(row)
    db.commit()
    return next(p for p in list_patches(db, block, body.layer).patches if p.id == row.id)


def _patch_or_404(db: Session, block: Block, patch_id: uuid.UUID) -> MapPatch:
    row = db.get(MapPatch, patch_id)
    if row is None or row.block_id != block.id:
        raise AppError("map_patch.not_found", 404)
    return row


def update_patch(
    db: Session, block: Block, patch_id: uuid.UUID, body: PatchPatch, if_match: str | None
) -> PatchOut:
    row = _patch_or_404(db, block, patch_id)
    _require_if_match(row.version, if_match)
    changed = False
    if body.status is not None and body.status != row.status:
        row.status = body.status
        changed = True
    if "notes" in body.model_fields_set:
        notes = (body.notes or "").strip() or None
        if notes != row.notes:
            row.notes = notes
            changed = True
    if body.observed_on is not None and body.observed_on != row.observed_on:
        row.observed_on = body.observed_on
        changed = True
    if changed:
        row.version += 1
        row.updated_at = datetime.now(UTC)
    db.commit()
    return next(p for p in list_patches(db, block, row.layer).patches if p.id == row.id)


def delete_patch(db: Session, block: Block, patch_id: uuid.UUID, if_match: str | None) -> None:
    row = _patch_or_404(db, block, patch_id)
    _require_if_match(row.version, if_match)
    db.delete(row)
    db.commit()
