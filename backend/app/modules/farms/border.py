"""Farm border (D-126): points kept for editing, a polygon for maps, measured by PostGIS.

Area and perimeter are never stored. They are measured on the WGS84 spheroid each time:
    area_ha     = ST_Area(border::geography) / 10000
    perimeter_m = ST_Perimeter(border::geography)
Source: PostGIS geography functions (geodesic area and length on the WGS84 spheroid).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.auth.models import AppUser
from app.modules.farms.models import Farm
from app.modules.farms.schemas import BorderIn, BorderMeasure, BorderOut, BorderPoint
from app.modules.registry.models import RecordVersion

MIN_POINTS = 3
MAX_POINTS = 500
_ENTITY = "farm_border"

_MEASURE_SQL = text(
    """
    SELECT
        ST_IsValid(g) AS is_valid,
        CAST(ST_Area(CAST(g AS geography)) / 10000 AS numeric(14, 4)) AS area_ha,
        CAST(ST_Perimeter(CAST(g AS geography)) AS numeric(14, 1)) AS perimeter_m
    FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(:geo), 4326) AS g) AS src
    """
)
_STORED_SQL = text(
    """
    SELECT
        CAST(ST_Area(CAST(border AS geography)) / 10000 AS numeric(14, 4)) AS area_ha,
        CAST(ST_Perimeter(CAST(border AS geography)) AS numeric(14, 1)) AS perimeter_m
    FROM farm WHERE id = :id AND border IS NOT NULL
    """
)


def _require_if_match(version: int, if_match: str | None) -> None:
    if if_match is None or if_match.strip() == "":
        raise AppError("conflict.version_required", 428)
    try:
        presented = int(if_match.strip().strip('"'))
    except ValueError:
        raise AppError("conflict.version", 409) from None
    if presented != version:
        raise AppError("conflict.version", 409)


def _invalid(code: str) -> AppError:
    return AppError("validation_error", 422, {"points": code})


def _open_ring(points: list[BorderPoint]) -> list[BorderPoint]:
    """Drop a closing point equal to the first one: the server closes the polygon."""
    if len(points) > 1 and (points[0].lat, points[0].lon) == (points[-1].lat, points[-1].lon):
        return points[:-1]
    return points


def _check_points(points: list[BorderPoint]) -> list[BorderPoint]:
    ring = _open_ring(points)
    if len(ring) < MIN_POINTS:
        raise _invalid("border.too_few_points")
    if len(ring) > MAX_POINTS:
        raise _invalid("border.too_many_points")
    for point in ring:
        if not (Decimal("-90") <= point.lat <= Decimal("90")) or not (
            Decimal("-180") <= point.lon <= Decimal("180")
        ):
            raise _invalid("border.coordinate_out_of_range")
    return ring


def _geojson(ring: list[BorderPoint]) -> str:
    closed = [*ring, ring[0]]
    positions = ",".join(f"[{point.lon},{point.lat}]" for point in closed)
    return f'{{"type":"Polygon","coordinates":[[{positions}]]}}'


def _measure(db: Session, ring: list[BorderPoint]) -> tuple[str, BorderMeasure]:
    """The polygon GeoJSON and its geodesic area and perimeter; 422 when it is not valid."""
    geo = _geojson(ring)
    try:
        with db.begin_nested():
            row = db.execute(_MEASURE_SQL, {"geo": geo}).one()
    except SQLAlchemyError:
        raise _invalid("border.invalid_polygon") from None
    if row.is_valid is not True or row.area_ha is None or row.area_ha <= 0:
        raise _invalid("border.invalid_polygon")
    return geo, BorderMeasure(area_ha=row.area_ha, perimeter_m=row.perimeter_m)


def _stored_points(farm: Farm) -> list[BorderPoint]:
    return [BorderPoint.model_validate(point) for point in farm.border_points or []]


def _points_json(ring: list[BorderPoint]) -> list[dict[str, Any]]:
    return [
        {
            "lat": str(point.lat),
            "lon": str(point.lon),
            "source": point.source,
            "accuracy_m": None if point.accuracy_m is None else str(point.accuracy_m),
        }
        for point in ring
    ]


def read_border(db: Session, farm: Farm) -> BorderOut:
    row = db.execute(_STORED_SQL, {"id": farm.id}).one_or_none()
    editor = db.get(AppUser, farm.border_updated_by) if farm.border_updated_by else None
    return BorderOut(
        points=_stored_points(farm),
        area_ha=row.area_ha if row is not None else None,
        perimeter_m=row.perimeter_m if row is not None else None,
        updated_at=farm.border_updated_at,
        updated_by_name=(editor.name or editor.email) if editor is not None else None,
        version=farm.version,
    )


def preview_border(db: Session, body: BorderIn) -> BorderMeasure:
    return _measure(db, _check_points(body.points))[1]


def _clean_reason(reason: str | None) -> str | None:
    if reason is None or reason.strip() == "":
        return None
    return reason.strip()


def _save(db: Session, farm: Farm, user: AppUser, changed: list[str], reason: str | None) -> None:
    now = datetime.now(UTC)
    farm.border_updated_at = now
    farm.border_updated_by = user.id
    farm.version += 1
    farm.updated_at = now
    db.add(
        RecordVersion(
            farm_id=farm.id,
            entity_type=_ENTITY,
            entity_id=farm.id,
            version=farm.version,
            changed_fields=changed,
            reason=_clean_reason(reason),
            user_id=user.id,
            changed_at=now,
        )
    )
    db.commit()
    db.refresh(farm)


def _stored_area(db: Session, farm: Farm) -> Decimal | None:
    row = db.execute(_STORED_SQL, {"id": farm.id}).one_or_none()
    return row.area_ha if row is not None else None


def _diff(
    before_count: int, before_area: Decimal | None, after_count: int, after_area: Decimal | None
) -> list[str]:
    """The record_version diff: point count and area (ha), "field:old->new"."""
    return [
        f"point_count:{before_count}->{after_count}",
        f"area_ha:{before_area if before_area is not None else 'null'}"
        f"->{after_area if after_area is not None else 'null'}",
    ]


def put_border(
    db: Session, farm: Farm, user: AppUser, body: BorderIn, if_match: str | None
) -> BorderOut:
    _require_if_match(farm.version, if_match)
    ring = _check_points(body.points)
    geo, measured = _measure(db, ring)
    changed = _diff(
        len(farm.border_points or []), _stored_area(db, farm), len(ring), measured.area_ha
    )
    farm.border = func.ST_SetSRID(func.ST_GeomFromGeoJSON(geo), 4326)
    farm.border_points = _points_json(ring)
    _save(db, farm, user, changed, body.reason)
    return read_border(db, farm)


def delete_border(db: Session, farm: Farm, user: AppUser, if_match: str | None) -> None:
    _require_if_match(farm.version, if_match)
    if farm.border is None and farm.border_points is None:
        return
    changed = _diff(len(farm.border_points or []), _stored_area(db, farm), 0, None)
    farm.border = None
    farm.border_points = None
    _save(db, farm, user, changed, None)
