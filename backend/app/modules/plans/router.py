import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentBlock, CurrentFarm, CurrentUser, Db
from app.modules.plans.ipm import create_ipm, delete_ipm, ipm_deviations, list_ipm, update_ipm
from app.modules.plans.schemas import (
    AssetDoneIn,
    AssetMaintenanceIn,
    AssetMaintenancePatch,
    CropPlanCreateIn,
    CropPlanOut,
    CropPlanPatch,
    CropPlanWeekPatch,
    DeviationsOut,
    IpmEntryOut,
    IpmIn,
    IpmListOut,
    IpmPatch,
    MaintenancePlanItemOut,
    MaintenancePlanOut,
    ProtocolIn,
    ProtocolListOut,
    ProtocolOut,
    ProtocolPatch,
    SeasonReviewOut,
    SignoffIn,
)
from app.modules.plans.service import (
    complete_asset_item,
    create_asset_item,
    create_crop_plan,
    create_protocol,
    crop_plan_deviations,
    delete_asset_item,
    delete_protocol,
    get_crop_plan,
    list_protocols,
    maintenance_deviations,
    maintenance_plan,
    protocol_deviations,
    season_review,
    sign_protocol,
    update_asset_item,
    update_crop_plan,
    update_crop_plan_week,
    update_protocol,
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


@blocks_router.patch("/crop-plan", response_model=CropPlanOut)
def patch_crop_plan(
    body: CropPlanPatch,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    season_year: Annotated[int, Query()],
    if_match: IfMatch = None,
) -> CropPlanOut:
    out = update_crop_plan(db, block, user, season_year, body, if_match)
    response.headers["ETag"] = str(out.version)
    return out


@blocks_router.get("/season-review", response_model=SeasonReviewOut)
def read_season_review(
    block: CurrentBlock, db: Db, season_year: Annotated[int, Query()]
) -> SeasonReviewOut:
    return season_review(db, block, season_year)


@farm_router.get("/protocols", response_model=ProtocolListOut)
def read_protocols(
    farm: CurrentFarm, db: Db, block_id: Annotated[uuid.UUID | None, Query()] = None
) -> ProtocolListOut:
    return list_protocols(db, farm, block_id)


@farm_router.get("/protocols/deviations", response_model=DeviationsOut)
def read_protocol_deviations(farm: CurrentFarm, db: Db) -> DeviationsOut:
    return protocol_deviations(db, farm)


@farm_router.post("/protocols", response_model=ProtocolOut, status_code=201)
def post_protocol(body: ProtocolIn, farm: CurrentFarm, db: Db) -> ProtocolOut:
    return create_protocol(db, farm, body)


@farm_router.patch("/protocols/{protocol_id}", response_model=ProtocolOut)
def patch_protocol(
    protocol_id: uuid.UUID,
    body: ProtocolPatch,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> ProtocolOut:
    return update_protocol(db, farm, user, protocol_id, body, if_match)


@farm_router.post("/protocols/{protocol_id}/signoffs", response_model=ProtocolOut)
def post_signoff(protocol_id: uuid.UUID, body: SignoffIn, farm: CurrentFarm, db: Db) -> ProtocolOut:
    return sign_protocol(db, farm, protocol_id, body)


@farm_router.delete("/protocols/{protocol_id}", status_code=204)
def remove_protocol(
    protocol_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_protocol(db, farm, protocol_id, if_match)
    return Response(status_code=204)


@blocks_router.get("/ipm", response_model=IpmListOut)
def read_ipm(block: CurrentBlock, db: Db) -> IpmListOut:
    return list_ipm(db, block)


@blocks_router.get("/ipm/deviations", response_model=DeviationsOut)
def read_ipm_deviations(block: CurrentBlock, db: Db) -> DeviationsOut:
    return ipm_deviations(db, block)


@blocks_router.post("/ipm", response_model=IpmEntryOut, status_code=201)
def post_ipm(body: IpmIn, block: CurrentBlock, db: Db) -> IpmEntryOut:
    return create_ipm(db, block, body)


@blocks_router.patch("/ipm/{entry_id}", response_model=IpmEntryOut)
def patch_ipm(
    entry_id: uuid.UUID,
    body: IpmPatch,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> IpmEntryOut:
    return update_ipm(db, block, user, entry_id, body, if_match)


@blocks_router.delete("/ipm/{entry_id}", status_code=204)
def remove_ipm(
    entry_id: uuid.UUID, block: CurrentBlock, db: Db, if_match: IfMatch = None
) -> Response:
    delete_ipm(db, block, entry_id, if_match)
    return Response(status_code=204)
