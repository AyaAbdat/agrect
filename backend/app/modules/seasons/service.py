"""Season starts per crop (D-142): read and replace the farm's list."""

import calendar
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.seasons import DEFAULT_START, FarmSeasons, bounds, farm_today, label_of
from app.modules.catalog.models import Crop
from app.modules.farms.models import Farm
from app.modules.registry.models import Block, BlockStatus
from app.modules.seasons.models import FarmCropSeason
from app.modules.seasons.schemas import (
    CropSeasonOut,
    SeasonStartOut,
    SeasonStartsIn,
    SeasonStartsOut,
)


def season_starts(db: Session, farm: Farm) -> SeasonStartsOut:
    seasons = FarmSeasons.load(db, farm)
    today = farm_today(farm.timezone)
    on_farm: set[uuid.UUID] = {
        crop_id
        for crop_id in db.scalars(
            select(Block.crop_id).where(
                Block.farm_id == farm.id,
                Block.crop_id.is_not(None),
                Block.status != BlockStatus.archived,
            )
        )
        if crop_id is not None
    }
    crops = db.scalars(select(Crop).order_by(Crop.sort, Crop.code)).all()
    rows: list[CropSeasonOut] = []
    for crop in crops:
        start = seasons.for_crop(crop.id)
        current = label_of(today, start)
        first, last = bounds(current, start)
        rows.append(
            CropSeasonOut(
                crop_id=crop.id,
                crop_code=crop.code,
                crop_name={"fr": crop.name_fr, "ar": crop.name_ar, "en": crop.name_en},
                month=start.month,
                day=start.day,
                source="entered" if crop.id in seasons.starts else "default",
                on_farm=crop.id in on_farm,
                current=current,
                current_start=first.isoformat(),
                current_end=last.isoformat(),
            )
        )
    rows.sort(key=lambda row: not row.on_farm)
    return SeasonStartsOut(
        default=SeasonStartOut(month=DEFAULT_START.month, day=DEFAULT_START.day),
        default_current=label_of(today, DEFAULT_START),
        crops=rows,
    )


def write_season_starts(db: Session, farm: Farm, body: SeasonStartsIn) -> SeasonStartsOut:
    errors: dict[str, str] = {}
    known = set(db.scalars(select(Crop.id)))
    seen: set[uuid.UUID] = set()
    for index, row in enumerate(body.crops):
        if row.crop_id not in known:
            errors[f"crops.{index}.crop_id"] = "season_start.crop_unknown"
        elif row.crop_id in seen:
            errors[f"crops.{index}.crop_id"] = "season_start.crop_twice"
        # A day must exist in that month in a leap year (29 February is allowed).
        if row.day > calendar.monthrange(2028, row.month)[1]:
            errors[f"crops.{index}.day"] = "season_start.day_invalid"
        seen.add(row.crop_id)
    if errors:
        raise AppError("validation_error", 422, errors)
    db.execute(delete(FarmCropSeason).where(FarmCropSeason.farm_id == farm.id))
    for row in body.crops:
        if (row.month, row.day) == (DEFAULT_START.month, DEFAULT_START.day):
            continue  # the default needs no row
        db.add(
            FarmCropSeason(
                farm_id=farm.id, crop_id=row.crop_id, start_month=row.month, start_day=row.day
            )
        )
    db.commit()
    return season_starts(db, farm)
