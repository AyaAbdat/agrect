import uuid
from typing import Literal

from pydantic import BaseModel, Field


class SeasonStartOut(BaseModel):
    month: int
    day: int


class CropSeasonOut(BaseModel):
    crop_id: uuid.UUID
    crop_code: str
    crop_name: dict[str, str]
    month: int
    day: int
    source: Literal["entered", "default"]
    # The crop grows on at least one block of the farm.
    on_farm: bool
    # Season today falls in for this crop, and its first and last day.
    current: int
    current_start: str
    current_end: str


class SeasonStartsOut(BaseModel):
    default: SeasonStartOut
    default_current: int
    crops: list[CropSeasonOut]


class CropSeasonIn(BaseModel):
    crop_id: uuid.UUID
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)


class SeasonStartsIn(BaseModel):
    """The whole list: a crop left out goes back to the default start (1 September)."""

    crops: list[CropSeasonIn] = Field(default_factory=list, max_length=200)
