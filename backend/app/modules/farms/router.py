from typing import Annotated

from fastapi import APIRouter, Header, Response

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.modules.farms.border import delete_border, preview_border, put_border, read_border
from app.modules.farms.schemas import (
    BorderIn,
    BorderMeasure,
    BorderOut,
    FarmOut,
    WeatherSourceUpdate,
)
from app.modules.farms.service import apply_weather_source, to_farm_out

router = APIRouter(prefix="/farms", tags=["farms"])
IfMatch = Annotated[str | None, Header(alias="If-Match")]


@router.get("/{farm_id}", response_model=FarmOut)
def read_farm(farm: CurrentFarm, db: Db) -> FarmOut:
    return to_farm_out(db, farm)


@router.put("/{farm_id}/weather-source", response_model=FarmOut)
def update_weather_source(body: WeatherSourceUpdate, farm: CurrentFarm, db: Db) -> FarmOut:
    apply_weather_source(
        db,
        farm,
        weather_source=body.weather_source,
        lat=body.lat,
        lon=body.lon,
        timezone=body.timezone,
    )
    return to_farm_out(db, farm)


@router.get("/{farm_id}/border", response_model=BorderOut)
def read_farm_border(farm: CurrentFarm, db: Db) -> BorderOut:
    return read_border(db, farm)


@router.put("/{farm_id}/border", response_model=BorderOut)
def update_farm_border(
    body: BorderIn, farm: CurrentFarm, user: CurrentUser, db: Db, if_match: IfMatch = None
) -> BorderOut:
    return put_border(db, farm, user, body, if_match)


@router.post("/{farm_id}/border/preview", response_model=BorderMeasure)
def preview_farm_border(body: BorderIn, farm: CurrentFarm, db: Db) -> BorderMeasure:
    return preview_border(db, body)


@router.delete("/{farm_id}/border", status_code=204)
def remove_farm_border(
    farm: CurrentFarm, user: CurrentUser, db: Db, if_match: IfMatch = None
) -> Response:
    delete_border(db, farm, user, if_match)
    return Response(status_code=204)
