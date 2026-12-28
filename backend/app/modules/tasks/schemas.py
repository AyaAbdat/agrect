import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.doneby import DoneByOut
from app.modules.equipment.models import MachineCategory
from app.modules.operations.schemas import ApiModel

TaskStatus = Literal["todo", "doing", "done"]


JobHours = Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)]


class JobIn(BaseModel):
    """What was done (D-129), only with a finished task: hours, then tractor and implement."""

    job_date: date | None = None
    hours: JobHours | None = None
    tractor_id: uuid.UUID | None = None
    implement_id: uuid.UUID | None = None


class TaskIn(JobIn):
    title: str = Field(max_length=200)
    notes: str | None = None
    block_id: uuid.UUID | None = None
    worker_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus = "todo"
    done_by_worker_id: uuid.UUID | None = None


class TaskPatch(JobIn):
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = None
    block_id: uuid.UUID | None = None
    worker_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus | None = None
    done_by_worker_id: uuid.UUID | None = None


class TaskMachineOut(ApiModel):
    id: uuid.UUID
    name: str
    category: MachineCategory


class TaskMachineListOut(ApiModel):
    machines: list[TaskMachineOut]


class JobCostLineOut(ApiModel):
    item: Literal["person", "tractor", "implement"]
    # Names the money switch of the amounts (D-124).
    source: Literal["labour", "machine"]
    hours: Decimal
    dzd_per_h: Decimal
    dzd: Decimal


class JobCostOut(ApiModel):
    lines: list[JobCostLineOut]
    total_dzd: Decimal | None
    missing_prices: list[str]
    labour_counted: bool
    equipment_counted: bool
    source: Literal["calculated"] = "calculated"


class JobOut(ApiModel):
    date: date
    hours: Decimal
    tractor: TaskMachineOut | None
    implement: TaskMachineOut | None
    source: Literal["entered"] = "entered"
    cost: JobCostOut


class TaskOut(ApiModel):
    id: uuid.UUID
    title: str
    notes: str | None
    block_id: uuid.UUID | None
    block_name: str | None
    worker_id: uuid.UUID | None
    worker_name: str | None
    due_on: date | None
    overdue: bool
    status: TaskStatus
    done_at: datetime | None
    version: int
    created_at: datetime
    done_by: DoneByOut | None = None
    job: JobOut | None = None


class TaskListOut(ApiModel):
    tasks: list[TaskOut]
