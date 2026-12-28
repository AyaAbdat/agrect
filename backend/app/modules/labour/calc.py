"""Pure labour calculations. No database and no I/O.

Source: AGRECT system design — Labour.
"""

from collections.abc import Iterable
from datetime import time
from decimal import ROUND_HALF_UP, Decimal


class CalcInputError(ValueError):
    """A labour input is missing, negative, or non-finite."""

    def __init__(self, field: str, code: str) -> None:
        self.field = field
        self.code = code
        super().__init__(code)


def _require_non_negative(value: Decimal, field: str, code: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise CalcInputError(field, code)
    return value


def labour_hours(entries: Iterable[tuple[int, Decimal]]) -> Decimal:
    """Total labour hours = Σ workers_count × hours_each.

    Each entry is ``(workers_count, hours_each)``; both must be non-negative.

    Source: AGRECT system design — Labour.
    """
    total = Decimal(0)
    for workers_count, hours_each in entries:
        if isinstance(workers_count, bool) or not isinstance(workers_count, int):
            raise CalcInputError("workers_count", "labour.headcount_invalid")
        if workers_count < 0:
            raise CalcInputError("workers_count", "labour.headcount_invalid")
        hours = _require_non_negative(hours_each, "hours_each", "labour.hours_invalid")
        total += Decimal(workers_count) * hours
    return total


def labour_norm_h_per_ha(total_hours: Decimal, total_area_ha: Decimal) -> Decimal | None:
    """Labour norm (h/ha) = Σ hours / Σ area worked, per operation type and crop.

    Returns ``None`` when the total area is zero (no norm can be given).

    Source: AGRECT system design — Labour.
    """
    hours = _require_non_negative(total_hours, "total_hours", "labour.hours_invalid")
    area = _require_non_negative(total_area_ha, "total_area_ha", "labour.area_invalid")
    if area == 0:
        return None
    return hours / area


def is_late(arrival: time | None, late_after: time | None) -> bool | None:
    """Late = arrival > late_after, both local times of the day.

    ``None`` when the arrival or the farm's setting is missing: no grace period is assumed.

    Source: D-136 (the farm sets late_after).
    """
    if arrival is None or late_after is None:
        return None
    return arrival > late_after


def left_early(departure: time | None, workday_end: time | None) -> bool | None:
    """Left early = departure < workday_end; ``None`` when either is missing.

    Source: D-136 (the farm sets workday_end).
    """
    if departure is None or workday_end is None:
        return None
    return departure < workday_end


def hours_worked(arrival: time | None, departure: time | None) -> Decimal | None:
    """Hours worked = departure - arrival, in hours rounded to 0.01 (half up).

    The same rule on a half day: no standard number of hours is assumed. Breaks are not
    deducted. ``None`` when a time is missing. The departure must be after the arrival.

    Source: D-136.
    """
    if arrival is None or departure is None:
        return None
    if departure <= arrival:
        raise CalcInputError("departure_time", "attendance.departure_before_arrival")
    minutes = (departure.hour - arrival.hour) * 60 + departure.minute - arrival.minute
    return (Decimal(minutes) / 60).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
