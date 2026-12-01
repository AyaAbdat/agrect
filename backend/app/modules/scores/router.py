from fastapi import APIRouter

from app.core.deps import CurrentFarm, Db
from app.modules.scores.schemas import ScoresOut
from app.modules.scores.service import farm_scores

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["scores"])


@farm_router.get("/scores", response_model=ScoresOut)
def read_scores(farm: CurrentFarm, db: Db) -> ScoresOut:
    return farm_scores(db, farm)
