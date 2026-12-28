"""Circle blocks for center pivots (D-127).

A circle block is entered as a center and one point on its edge (WGS84, latitude first).
PostGIS gives the radius (ST_Distance on geography) and the outline
(ST_Buffer(center::geography, radius_m)), so the gross area stays a database calculation:
the buffer is stored as the block outline and measured like any drawn outline.
"""

import json
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.modules.registry.models import Block, BlockShape
from app.modules.registry.schemas import LatLon

_CIRCLE_SQL = text(
    """
    WITH p AS (
        SELECT ST_SetSRID(ST_MakePoint(:clon, :clat), 4326)::geography AS c,
               ST_SetSRID(ST_MakePoint(:elon, :elat), 4326)::geography AS e
    ), r AS (
        SELECT c, CAST(ST_Distance(c, e) AS numeric(10, 2)) AS radius_m FROM p
    )
    SELECT radius_m,
           CASE WHEN radius_m > 0
                THEN ST_AsGeoJSON(ST_Buffer(c, radius_m::float8)::geometry)
           END AS outline
    FROM r
    """
)


@dataclass(frozen=True)
class Circle:
    center: dict[str, Any]
    radius_m: Decimal
    outline: dict[str, Any]


def point_geojson(point: LatLon) -> dict[str, Any]:
    return {"type": "Point", "coordinates": [float(point.lon), float(point.lat)]}


def circle_errors(
    shape: str,
    *,
    center: LatLon | None,
    edge: LatLon | None,
    outline_given: bool,
    shape_changed: bool,
) -> dict[str, str]:
    """Field errors for the circle inputs of a block create or update."""
    if shape != BlockShape.circle:
        if center is not None or edge is not None:
            return {"shape": "block.circle_inputs_need_circle"}
        return {}
    errors: dict[str, str] = {}
    if outline_given:
        errors["outline"] = "block.circle_outline_not_allowed"
    if shape_changed or center is not None or edge is not None:
        if center is None:
            errors["center"] = "block.circle_center_required"
        if edge is None:
            errors["edge"] = "block.circle_edge_required"
    return errors


def measure_circle(db: Session, center: LatLon, edge: LatLon) -> Circle | None:
    """Radius and buffer outline from PostGIS; None when the edge is on the center."""
    row = db.execute(
        _CIRCLE_SQL,
        {"clat": center.lat, "clon": center.lon, "elat": edge.lat, "elon": edge.lon},
    ).one()
    if row.outline is None:
        return None
    return Circle(
        center=point_geojson(center),
        radius_m=Decimal(str(row.radius_m)),
        outline=json.loads(row.outline),
    )


def center_of(db: Session, block_id: uuid.UUID) -> LatLon | None:
    """The stored center of a circle block, latitude first."""
    row = db.execute(
        select(func.ST_Y(Block.center), func.ST_X(Block.center)).where(Block.id == block_id)
    ).one()
    if row[0] is None:
        return None
    places = Decimal("0.000001")
    return LatLon(
        lat=Decimal(str(row[0])).quantize(places), lon=Decimal(str(row[1])).quantize(places)
    )
