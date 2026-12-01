import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from app.modules.operations.schemas import ApiModel

Band = Literal["green", "amber", "red", "none"]


class ScoreParts(ApiModel):
    score: Decimal | None
    water: Decimal | None
    soil: Decimal | None
    crop: Decimal | None
    band: Band


class BlockScoreOut(ScoreParts):
    block_id: uuid.UUID
    name: str
    area_ha: Decimal | None
    has_plan: bool


class WeekScoreOut(ScoreParts):
    week_start: date


class ScoresOut(ApiModel):
    today: date
    from_week: date
    to_week: date
    farm: ScoreParts
    blocks: list[BlockScoreOut]
    weeks: list[WeekScoreOut]
    source: Literal["calculated"] = "calculated"
