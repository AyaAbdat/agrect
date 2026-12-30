"""Farm weeks run Sunday to Saturday; Friday and Saturday are the weekend (urgent fix 5).

Crop-plan rows keep their Monday keys (stored data, D-087); everything shown as
"this week", "last week" or a weekly total uses these helpers.
"""

from datetime import date, timedelta

WEEK = timedelta(days=7)
WEEKEND = (4, 5)  # date.weekday(): Friday, Saturday


def sunday_of(day: date) -> date:
    """Sunday that starts the farm week containing ``day``."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def is_week_start(day: date) -> bool:
    return day.weekday() == 6


def is_weekend(day: date) -> bool:
    return day.weekday() in WEEKEND
