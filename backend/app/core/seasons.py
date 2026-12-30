"""Seasons by harvest year (D-142).

A season belongs to a crop, not to a calendar year. The farmer sets, for each crop, the day its
season starts (farm_crop_season); a crop with no setting starts on 1 September (the Sep–Aug
season of the other-updates PDF). A season is labelled by the year it ends: wheat starting on
1 September 2026 is season 2027, shown "2027 (2026-2027)". A season starting on 1 January is a
calendar year. Records go to the season of their block's crop by their date; farm-wide records
(no block) use the default season.
"""

from __future__ import annotations

import calendar
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SeasonStart:
    month: int
    day: int

    @property
    def calendar_year(self) -> bool:
        return self.month == 1 and self.day == 1


DEFAULT_START = SeasonStart(9, 1)


def _start_in(year: int, start: SeasonStart) -> date:
    return date(year, start.month, min(start.day, calendar.monthrange(year, start.month)[1]))


def label_of(day: date, start: SeasonStart = DEFAULT_START) -> int:
    """Season (the year it ends) that ``day`` falls in."""
    if start.calendar_year:
        return day.year
    return day.year + 1 if day >= _start_in(day.year, start) else day.year


def bounds(label: int, start: SeasonStart = DEFAULT_START) -> tuple[date, date]:
    """First and last day of season ``label``."""
    if start.calendar_year:
        return date(label, 1, 1), date(label, 12, 31)
    return _start_in(label - 1, start), _start_in(label, start) - timedelta(days=1)


def contains(label: int, day: date, start: SeasonStart = DEFAULT_START) -> bool:
    first, last = bounds(label, start)
    return first <= day <= last


def farm_today(timezone: str) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(timezone)).date()


class FarmSeasons:
    """Season starts of one farm, loaded once per request."""

    def __init__(self, starts: dict[uuid.UUID, SeasonStart], timezone: str) -> None:
        self.starts = starts
        self.timezone = timezone

    @classmethod
    def load(cls, db: Session, farm: object) -> FarmSeasons:
        from app.modules.seasons.models import FarmCropSeason

        farm_id = farm.id  # type: ignore[attr-defined]
        rows = db.scalars(select(FarmCropSeason).where(FarmCropSeason.farm_id == farm_id)).all()
        starts = {row.crop_id: SeasonStart(row.start_month, row.start_day) for row in rows}
        return cls(starts, farm.timezone)  # type: ignore[attr-defined]

    def for_crop(self, crop_id: uuid.UUID | None) -> SeasonStart:
        if crop_id is None:
            return DEFAULT_START
        return self.starts.get(crop_id, DEFAULT_START)

    def for_block(self, block: object | None) -> SeasonStart:
        if block is None:
            return DEFAULT_START
        return self.for_crop(getattr(block, "crop_id", None))

    def current(self, block: object | None = None) -> int:
        """The season today falls in, for this block's crop (or the farm default)."""
        return label_of(farm_today(self.timezone), self.for_block(block))

    def block_bounds(self, block: object | None, label: int) -> tuple[date, date]:
        return bounds(label, self.for_block(block))

    def union_bounds(self, blocks: Iterable[object], label: int) -> tuple[date, date]:
        """Smallest range holding season ``label`` of every block given and the farm default."""
        ranges = [bounds(label, DEFAULT_START)] + [self.block_bounds(b, label) for b in blocks]
        return min(r[0] for r in ranges), max(r[1] for r in ranges)


def in_block_season(
    seasons: FarmSeasons,
    blocks_by_id: dict[uuid.UUID, object],
    block_id: uuid.UUID | None,
    label: int,
    day: date,
) -> bool:
    """Whether a record of ``block_id`` dated ``day`` belongs to season ``label``."""
    block = blocks_by_id.get(block_id) if block_id is not None else None
    return contains(label, day, seasons.for_block(block))


@dataclass
class SeasonGroup:
    """Blocks whose crops share one season start, with that season's first and last day.

    ``farm_wide`` marks the default group, which also holds records with no block.
    """

    start: date
    end: date
    block_ids: set[uuid.UUID]
    farm_wide: bool

    def holds(self, block_id: uuid.UUID | None) -> bool:
        return block_id in self.block_ids if block_id is not None else self.farm_wide


def season_groups(seasons: FarmSeasons, blocks: Iterable[object], label: int) -> list[SeasonGroup]:
    """Season ``label`` of every block, grouped by start, so a farm total reads each block
    in its own season and farm-wide records in the default one (D-142)."""
    by_start: dict[SeasonStart, set[uuid.UUID]] = {DEFAULT_START: set()}
    for block in blocks:
        by_start.setdefault(seasons.for_block(block), set()).add(block.id)  # type: ignore[attr-defined]
    groups: list[SeasonGroup] = []
    for start, ids in by_start.items():
        first, last = bounds(label, start)
        groups.append(SeasonGroup(first, last, ids, start == DEFAULT_START))
    return groups
