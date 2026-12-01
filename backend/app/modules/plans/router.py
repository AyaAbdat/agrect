import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentBlock, CurrentFarm, CurrentUser, Db
from app.modules.plans.schemas import (
    AssetDoneIn,
    AssetMaintenanceIn,
    AssetMaintenancePatch,
    CropPlanCreateIn,
    CropPlanOut,
    CropPlanWeekPatch,
    DeviationsOut,
    MaintenancePlanItemOut,
    MaintenancePlanOut,
)
from app.modules.plans.service import (
    complete_asset_item,
    create_asset_item,
    create_crop_plan,
    crop_plan_deviations,
    delete_asset_item,
    get_crop_plan,
    maintenance_deviations,
    maintenance_plan,
    update_asset_item,
    update_crop_plan_week,
)

IfMatch = Annotated[str | None, Header(alias="If-Match")]

blocks_router = APIRouter(prefix="/blocks/{block_id}", tags=["plans"])


@blocks_router.post("/crop-plan", response_model=CropPlanOut, status_code=201)
def post_crop_plan(
    body: CropPlanCreateIn, block: CurrentBlock, user: CurrentUser, db: Db, response: Response
) -> CropPlanOut:
    out = create_crop_plan(db, block, user, body)
    response.headers["ETag"] = str(out.version)
    return out


@blocks_router.get("/crop-plan", response_model=CropPlanOut)
def read_crop_plan(
    block: CurrentBlock, db: Db, response: Response, season_year: Annotated[int, Query()]
) -> CropPlanOut:
    out = get_crop_plan(db, block, season_year)
    response.headers["ETag"] = str(out.version)
    return out


@blocks_router.patch("/crop-plan/weeks/{week_start}", response_model=CropPlanOut)
def patch_crop_plan_week(
    week_start: date,
    body: CropPlanWeekPatch,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
    season_year: Annotated[int | None, Query()] = None,
) -> CropPlanOut:
    out = update_crop_plan_week(db, block, user, season_year, week_start, body, if_match)
    response.headers["ETag"] = str(out.version)
    return out


@blocks_router.get("/crop-plan/deviations", response_model=DeviationsOut)
def read_crop_plan_deviations(
    block: CurrentBlock, db: Db, season_year: Annotated[int, Query()]
) -> DeviationsOut:
    return crop_plan_deviations(db, block, season_year)


farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["plans"])


@farm_router.get("/maintenance-plan", response_model=MaintenancePlanOut)
def read_maintenance_plan(
    farm: CurrentFarm, db: Db, block_id: Annotated[uuid.UUID | None, Query()] = None
) -> MaintenancePlanOut:
    return maintenance_plan(db, farm, block_id)


@farm_router.get("/maintenance-plan/deviations", response_model=DeviationsOut)
def read_maintenance_deviations(
    farm: CurrentFarm, db: Db, block_id: Annotated[uuid.UUID | None, Query()] = None
) -> DeviationsOut:
    return maintenance_deviations(db, farm, block_id)


@farm_router.post("/maintenance-items", response_model=MaintenancePlanItemOut, status_code=201)
def post_maintenance_item(
    body: AssetMaintenanceIn, farm: CurrentFarm, user: CurrentUser, db: Db
) -> MaintenancePlanItemOut:
    return create_asset_item(db, farm, user, body)


@farm_router.patch("/maintenance-items/{item_id}", response_model=MaintenancePlanItemOut)
def patch_maintenance_item(
    item_id: uuid.UUID,
    body: AssetMaintenancePatch,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> MaintenancePlanItemOut:
    return update_asset_item(db, farm, user, item_id, body, if_match)


@farm_router.post("/maintenance-items/{item_id}/done", response_model=MaintenancePlanItemOut)
def post_maintenance_done(
    item_id: uuid.UUID,
    body: AssetDoneIn,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> MaintenancePlanItemOut:
    return complete_asset_item(db, farm, user, item_id, body, if_match)


@farm_router.delete("/maintenance-items/{item_id}", status_code=204)
def remove_maintenance_item(
    item_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_asset_item(db, farm, item_id, if_match)
    return Response(status_code=204)
