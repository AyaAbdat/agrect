import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel

from app.modules.operations.schemas import ApiModel

PatchStatus = Literal["infested", "controlled", "partial", "not_controlled"]


class PatchIn(BaseModel):
    layer: Literal["weeds"] = "weeds"
    status: PatchStatus = "infested"
    geometry: dict[str, Any]
    observed_on: date | None = None
    notes: str | None = None


class PatchPatch(BaseModel):
    status: PatchStatus | None = None
    notes: str | None = None
    observed_on: date | None = None


class PatchOut(ApiModel):
    id: uuid.UUID
    layer: str
    status: str
    geometry: dict[str, Any]
    area_ha: Decimal
    observed_on: date
    notes: str | None
    version: int


class PatchSummaryOut(ApiModel):
    infested_ha: Decimal
    controlled_ha: Decimal
    partial_ha: Decimal
    not_controlled_ha: Decimal
    source: Literal["calculated"] = "calculated"


class PatchListOut(ApiModel):
    summary: PatchSummaryOut
    patches: list[PatchOut]
