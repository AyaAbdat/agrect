import uuid
from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentFarm, Db
from app.modules.dashboards.schemas import (
    ChartIn,
    ChartListOut,
    ChartOut,
    ChartPatch,
    SeriesMetricOut,
    SeriesOut,
)
from app.modules.dashboards.service import (
    create_chart,
    delete_chart,
    list_charts,
    list_metrics,
    series,
    update_chart,
)

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["dashboards"])


def _etag(response: Response, version: int) -> None:
    response.headers["ETag"] = str(version)


@farm_router.get("/series/metrics", response_model=list[SeriesMetricOut])
def get_series_metrics(_farm: CurrentFarm) -> list[SeriesMetricOut]:
    return list_metrics()


@farm_router.get("/series", response_model=SeriesOut)
def get_series(
    farm: CurrentFarm,
    db: Db,
    metric: Annotated[str, Query()],
    block_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[Date | None, Query(alias="from")] = None,
    date_to: Annotated[Date | None, Query(alias="to")] = None,
) -> SeriesOut:
    return series(db, farm, metric, block_id, date_from, date_to)


@farm_router.get("/dashboard-charts", response_model=ChartListOut)
def get_charts(farm: CurrentFarm, db: Db) -> ChartListOut:
    return list_charts(db, farm)


@farm_router.post("/dashboard-charts", response_model=ChartOut, status_code=201)
def post_chart(body: ChartIn, farm: CurrentFarm, db: Db, response: Response) -> ChartOut:
    saved = create_chart(db, farm, body)
    _etag(response, saved.version)
    return saved


@farm_router.patch("/dashboard-charts/{chart_id}", response_model=ChartOut)
def patch_chart(
    chart_id: uuid.UUID,
    body: ChartPatch,
    farm: CurrentFarm,
    db: Db,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> ChartOut:
    saved = update_chart(db, farm, chart_id, body, if_match)
    _etag(response, saved.version)
    return saved


@farm_router.delete("/dashboard-charts/{chart_id}", status_code=204)
def remove_chart(
    chart_id: uuid.UUID,
    farm: CurrentFarm,
    db: Db,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Response:
    delete_chart(db, farm, chart_id, if_match)
    return Response(status_code=204)
