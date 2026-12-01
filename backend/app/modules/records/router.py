import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import CurrentFarm, Db
from app.modules.records.schemas import (
    FertiliserRecordsOut,
    IrrigationRecordsOut,
    SprayRecordsOut,
)
from app.modules.records.service import fertiliser_records, irrigation_records, spray_records

farm_router = APIRouter(prefix="/farms/{farm_id}/records", tags=["records"])

From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]
Blocks = Annotated[list[uuid.UUID] | None, Query(alias="block_id")]


@farm_router.get("/spray", response_model=SprayRecordsOut)
def get_spray(
    farm: CurrentFarm, db: Db, date_from: From = None, date_to: To = None, blocks: Blocks = None
) -> SprayRecordsOut:
    return spray_records(db, farm, date_from, date_to, blocks)


@farm_router.get("/fertiliser", response_model=FertiliserRecordsOut)
def get_fertiliser(
    farm: CurrentFarm, db: Db, date_from: From = None, date_to: To = None, blocks: Blocks = None
) -> FertiliserRecordsOut:
    return fertiliser_records(db, farm, date_from, date_to, blocks)


@farm_router.get("/irrigation", response_model=IrrigationRecordsOut)
def get_irrigation(
    farm: CurrentFarm, db: Db, date_from: From = None, date_to: To = None, blocks: Blocks = None
) -> IrrigationRecordsOut:
    return irrigation_records(db, farm, date_from, date_to, blocks)
