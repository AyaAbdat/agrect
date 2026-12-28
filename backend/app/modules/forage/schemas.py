import datetime as dt
import uuid

from pydantic import BaseModel, Field

from app.core.doneby import DoneByOut


class ForageCutIn(BaseModel):
    date: dt.date
    notes: str | None = Field(default=None, max_length=2000)
    done_by_worker_id: uuid.UUID | None = None


class ForageCutOut(BaseModel):
    id: uuid.UUID
    block_id: uuid.UUID
    date: dt.date
    notes: str | None
    done_by: DoneByOut
    version: int


class ForageCutListOut(BaseModel):
    cuts: list[ForageCutOut]
