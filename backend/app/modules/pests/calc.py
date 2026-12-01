"""Pure trap arithmetic (D-114). No database and no I/O.

Every threshold is the grower's own figure, in captures per check; AGRECT holds
no pest thresholds of its own.

Source: AGRECT system design — Pests (traps, counts and thresholds).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

WINDOW_DAYS = 14
HALF = 7
# The trap alert only uses a count taken in the last ALERT_MAX_AGE_DAYS days.
ALERT_MAX_AGE_DAYS = 7


@dataclass(frozen=True)
class TrapSummary:
    latest_count: int | None
    latest_on: date | None
    count_today: int | None
    trend_pct: Decimal | None
    days_above: int | None
    status: str  # no_threshold | no_count | below | above


def window(today: date) -> list[date]:
    """The 14 days ending today, oldest first."""
    return [today - timedelta(days=offset) for offset in range(WINDOW_DAYS - 1, -1, -1)]


def _mean(values: list[int]) -> Decimal | None:
    if not values:
        return None
    return Decimal(sum(values)) / Decimal(len(values))


def trend_pct(counts: Mapping[date, int], today: date) -> Decimal | None:
    """Mean count of the last 7 days against the mean of the 7 days before, in %.

    Only days with a count enter a mean. None when either half has no count or
    the earlier mean is 0 (no percentage of zero).
    """
    recent = [counts[d] for d in window(today)[HALF:] if d in counts]
    earlier = [counts[d] for d in window(today)[:HALF] if d in counts]
    recent_mean, earlier_mean = _mean(recent), _mean(earlier)
    if recent_mean is None or earlier_mean is None or earlier_mean == 0:
        return None
    change = (recent_mean - earlier_mean) / earlier_mean * Decimal(100)
    return change.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def days_above(counts: Mapping[date, int], today: date, threshold: Decimal | None) -> int | None:
    """Days in the last 14 whose count is at or above the threshold."""
    if threshold is None:
        return None
    return sum(1 for d in window(today) if d in counts and Decimal(counts[d]) >= threshold)


def summarise(counts: Mapping[date, int], today: date, threshold: Decimal | None) -> TrapSummary:
    """Latest count, today's count, trend, days above and status of one trap."""
    past = [d for d in counts if d <= today]
    latest_on = max(past) if past else None
    latest = None if latest_on is None else counts[latest_on]
    if threshold is None:
        status = "no_threshold"
    elif latest is None:
        status = "no_count"
    else:
        status = "above" if Decimal(latest) >= threshold else "below"
    return TrapSummary(
        latest_count=latest,
        latest_on=latest_on,
        count_today=counts.get(today),
        trend_pct=trend_pct(counts, today),
        days_above=days_above(counts, today, threshold),
        status=status,
    )


def alert_due(
    latest_count: int | None, latest_on: date | None, threshold: Decimal | None, today: date
) -> bool:
    """A recent count (within ALERT_MAX_AGE_DAYS) at or above the grower's threshold."""
    if latest_count is None or latest_on is None or threshold is None:
        return False
    if (today - latest_on).days >= ALERT_MAX_AGE_DAYS:
        return False
    return Decimal(latest_count) >= threshold
