from __future__ import annotations

import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.doneby import DoneByOut
from app.modules.equipment.models import MachineCategory, MachineStatus, MachineType
from app.modules.operations.schemas import ApiModel, OptionalDecimal

FuelType = Literal["diesel", "petrol", "gas", "electric"]
WidthM = Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)]
ServiceH = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=1)]
PurchaseDzd = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class MachineDetailsIn(BaseModel):
    """D-129 details. An implement has no engine: sending an engine or fuel field gives 422."""

    fuel_type: FuelType | None = None
    assigned_block_id: uuid.UUID | None = None
    working_width_m: WidthM | None = None
    wear_parts: str | None = Field(default=None, max_length=2000)
    next_service_h: ServiceH | None = None
    purchase_dzd: PurchaseDzd | None = None
    purchase_date: Date | None = None


class MachineIn(MachineDetailsIn):
    category: MachineCategory = MachineCategory.powered
    type: MachineType
    name: str
    status: MachineStatus = MachineStatus.ok
    engine_hours_reading: OptionalDecimal = None
    reading_date: Date | None = None


class MachinePatch(MachineDetailsIn):
    category: MachineCategory | None = None
    type: MachineType | None = None
    name: str | None = None
    status: MachineStatus | None = None
    engine_hours_reading: OptionalDecimal = None
    reading_date: Date | None = None
    reason: str | None = None


class MachineOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    type: MachineType
    name: str
    status: MachineStatus
    engine_hours_reading: Decimal | None
    reading_date: Date | None
    category: MachineCategory
    fuel_type: FuelType | None
    assigned_block_id: uuid.UUID | None
    working_width_m: Decimal | None
    wear_parts: str | None
    next_service_h: Decimal | None
    purchase_dzd: Decimal | None
    purchase_date: Date | None
    version: int
    created_at: datetime
    updated_at: datetime


class MachineListItemOut(MachineOut):
    """A machine row with what the list shows (additive to MachineOut)."""

    current_engine_hours: Decimal | None
    current_engine_hours_source: Literal["calculated"] | None
    # Current engine hours have reached next_service_h; null when either is unknown.
    next_service_due: bool | None
    maintenance: list[MaintenanceOut]


class MachineListOut(ApiModel):
    machines: list[MachineListItemOut]


class MaintenanceIn(BaseModel):
    task: str
    interval_h: OptionalDecimal = None
    interval_days: int | None = Field(default=None, gt=0)
    last_done_date: Date | None = None
    last_done_h: OptionalDecimal = None


class MaintenancePatch(BaseModel):
    task: str | None = None
    interval_h: OptionalDecimal = None
    interval_days: int | None = Field(default=None, gt=0)
    last_done_date: Date | None = None
    last_done_h: OptionalDecimal = None
    reason: str | None = None


class MaintenanceDoneIn(BaseModel):
    date: Date
    engine_hours: OptionalDecimal = None


class MaintenanceDueOut(ApiModel):
    due_by_hours: bool
    due_by_date: bool
    next_due_h: Decimal | None
    next_due_date: Date | None
    overdue: bool
    source: Literal["calculated"] = "calculated"


class MachineBriefOut(ApiModel):
    id: uuid.UUID
    name: str


class MaintenanceOut(ApiModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    machine: MachineBriefOut
    task: str
    interval_h: Decimal | None
    interval_days: int | None
    last_done_date: Date | None
    last_done_h: Decimal | None
    due: MaintenanceDueOut
    version: int
    created_at: datetime
    updated_at: datetime


class MaintenanceListOut(ApiModel):
    items: list[MaintenanceOut]


class MachineSeasonUseOut(ApiModel):
    season: int
    uses_count: int
    hours: Decimal
    fuel_l: Decimal
    area_ha: Decimal
    avg_work_rate_ha_h: Decimal | None
    # Jobs (finished tasks with hours, D-129) are apart: they have no area for the work rate.
    jobs_count: int
    job_hours: Decimal
    source: Literal["calculated"] = "calculated"


class MachineDetailOut(MachineOut):
    current_engine_hours: Decimal | None
    current_engine_hours_source: Literal["calculated"] | None
    next_service_due: bool | None
    uses_this_season: MachineSeasonUseOut
    maintenance: list[MaintenanceOut]


MachineListItemOut.model_rebuild()
MachineListOut.model_rebuild()


class UpkeepIn(BaseModel):
    """A genset/machine upkeep entry (D-128): refuel needs litres; no money here (P3b)."""

    kind: Literal["refuel", "oil_change", "parts", "repair"]
    date: Date
    fuel_l: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=1)
    engine_hours: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=1)
    parts: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    done_by_worker_id: uuid.UUID | None = None


class UpkeepOut(ApiModel):
    id: uuid.UUID
    machine_id: uuid.UUID
    kind: Literal["refuel", "oil_change", "parts", "repair"]
    date: Date
    fuel_l: Decimal | None
    engine_hours: Decimal | None
    parts: str | None
    notes: str | None
    done_by: DoneByOut
    entered_by: uuid.UUID
    version: int
    created_at: datetime


class UpkeepListOut(ApiModel):
    entries: list[UpkeepOut]
