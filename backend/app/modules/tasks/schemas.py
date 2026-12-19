import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.doneby import DoneByOut
from app.modules.operations.schemas import ApiModel

TaskStatus = Literal["todo", "doing", "done"]


class TaskIn(BaseModel):
    title: str = Field(max_length=200)
    notes: str | None = None
    block_id: uuid.UUID | None = None
    worker_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus = "todo"
    done_by_worker_id: uuid.UUID | None = None


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = None
    block_id: uuid.UUID | None = None
    worker_id: uuid.UUID | None = None
    due_on: date | None = None
    status: TaskStatus | None = None
    done_by_worker_id: uuid.UUID | None = None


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


class TaskListOut(ApiModel):
    tasks: list[TaskOut]
