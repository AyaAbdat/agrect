"""Center pivot routes under a block (part pivots_gensets; writes need add access)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentBlock, CurrentFarm, CurrentUser, Db
from app.modules.pivots import costs, logs, service
from app.modules.pivots.schemas import (
    CalibrationIn,
    CalibrationOut,
    HourMeterIn,
    PivotCompareOut,
    PivotCostsOut,
    PivotHistoryOut,
    PivotIn,
    PivotLogCalcOut,
    PivotLogIn,
    PivotLogListOut,
    PivotLogOut,
    PivotOut,
    SpeedOut,
)

blocks_router = APIRouter(prefix="/blocks/{block_id}/pivot", tags=["pivots"])
farm_router = APIRouter(prefix="/farms/{farm_id}/pivots", tags=["pivots"])

IfMatch = Annotated[str | None, Header(alias="If-Match")]
Season = Annotated[int | None, Query(ge=2000, le=2100)]
From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]


def _etag(response: Response, version: int) -> None:
    response.headers["ETag"] = str(version)


@blocks_router.get("", response_model=PivotOut)
def read_pivot(block: CurrentBlock, db: Db, response: Response) -> PivotOut:
    out = service.read_pivot(db, block)
    _etag(response, out.version)
    return out


@blocks_router.put("", response_model=PivotOut)
def put_pivot(
    body: PivotIn,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> PivotOut:
    out = service.put_pivot(db, block, user, body, if_match)
    _etag(response, out.version)
    return out


@blocks_router.get("/calibration", response_model=CalibrationOut)
def read_calibration(block: CurrentBlock, db: Db, response: Response) -> CalibrationOut:
    out = service.read_calibration(db, block)
    _etag(response, out.version)
    return out


@blocks_router.put("/calibration", response_model=CalibrationOut)
def put_calibration(
    body: CalibrationIn,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> CalibrationOut:
    out = service.put_calibration(db, block, user, body, if_match)
    _etag(response, out.version)
    return out


@blocks_router.get("/speed", response_model=SpeedOut)
def read_speed(block: CurrentBlock, db: Db, pct: Annotated[int, Query()]) -> SpeedOut:
    return service.speed(db, block, pct)


@blocks_router.put("/hour-meter", response_model=PivotOut)
def put_hour_meter(
    body: HourMeterIn,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> PivotOut:
    out = service.put_hour_meter(db, block, user, body, if_match)
    _etag(response, out.version)
    return out


@blocks_router.get("/history", response_model=list[PivotHistoryOut])
def read_history(block: CurrentBlock, db: Db) -> list[PivotHistoryOut]:
    return service.history(db, block)


# --- Pivot logs (D-128) ---------------------------------------------------------------------


@blocks_router.get("/logs", response_model=PivotLogListOut)
def read_logs(block: CurrentBlock, db: Db) -> PivotLogListOut:
    return logs.list_logs(db, block)


@blocks_router.post("/logs/preview", response_model=PivotLogCalcOut)
def preview_log(body: PivotLogIn, block: CurrentBlock, db: Db) -> PivotLogCalcOut:
    return logs.preview(db, block, body)


@blocks_router.post("/logs", response_model=PivotLogOut, status_code=201)
def create_log(
    body: PivotLogIn, block: CurrentBlock, user: CurrentUser, db: Db, response: Response
) -> PivotLogOut:
    out = logs.create_log(db, block, user, body)
    _etag(response, out.version)
    return out


@blocks_router.patch("/logs/{log_id}", response_model=PivotLogOut)
def update_log(
    log_id: uuid.UUID,
    body: PivotLogIn,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> PivotLogOut:
    out = logs.update_log(db, block, user, log_id, body, if_match)
    _etag(response, out.version)
    return out


@blocks_router.delete("/logs/{log_id}", status_code=204)
def delete_log(
    log_id: uuid.UUID,
    block: CurrentBlock,
    user: CurrentUser,
    db: Db,
    if_match: IfMatch = None,
) -> Response:
    logs.delete_log(db, block, user, log_id, if_match)
    return Response(status_code=204)


# --- Pivot costs (D-132) ----------------------------------------------------------------------


@blocks_router.get("/costs", response_model=PivotCostsOut)
def read_costs(
    block: CurrentBlock,
    db: Db,
    season: Season = None,
    date_from: From = None,
    date_to: To = None,
) -> PivotCostsOut:
    return costs.pivot_costs(db, block, season, date_from, date_to)


@farm_router.get("/compare", response_model=PivotCompareOut)
def compare(
    farm: CurrentFarm,
    db: Db,
    season: Season = None,
    date_from: From = None,
    date_to: To = None,
) -> PivotCompareOut:
    return costs.compare_pivots(db, farm, season, date_from, date_to)
