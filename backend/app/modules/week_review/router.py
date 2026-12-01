from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import CurrentFarm, Db
from app.modules.week_review.schemas import WeekReviewOut
from app.modules.week_review.service import week_review

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["week-review"])


@farm_router.get("/week-review", response_model=WeekReviewOut)
def get_week_review(
    farm: CurrentFarm,
    db: Db,
    week_start: Annotated[Date | None, Query()] = None,
) -> WeekReviewOut:
    return week_review(db, farm, week_start)
