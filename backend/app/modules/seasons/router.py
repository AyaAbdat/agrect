from fastapi import APIRouter

from app.core.deps import CurrentFarm, Db
from app.modules.seasons.schemas import SeasonStartsIn, SeasonStartsOut
from app.modules.seasons.service import season_starts, write_season_starts

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["seasons"])


@farm_router.get("/season-starts", response_model=SeasonStartsOut)
def get_season_starts(farm: CurrentFarm, db: Db) -> SeasonStartsOut:
    return season_starts(db, farm)


@farm_router.put("/season-starts", response_model=SeasonStartsOut)
def put_season_starts(body: SeasonStartsIn, farm: CurrentFarm, db: Db) -> SeasonStartsOut:
    return write_season_starts(db, farm, body)
