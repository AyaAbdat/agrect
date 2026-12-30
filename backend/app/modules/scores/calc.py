"""Plan-vs-actual scores (D-116). Pure; no database and no I/O.

A score says how closely the farm followed its own plan; it is not an agronomic
judgement. 100 = actual equals the planned amount. Each week the score drops by
the share the actual was above or below the plan, floored at 0:

    week score = max(0, 100 × (1 − |actual − planned| / planned))
    planned 0: 100 when nothing was applied, else 0

Water = mean weekly irrigation score; Crop = mean weekly N, P and K scores;
Soil = 100 × days the soil-water balance was "ok" / days with a balance status
(irrigate_soon or ok; no_data days are left out). Block score = mean of the parts
that have data. Farm figures are weighted by block area when every scored block
has an area, else a plain mean.

Source: AGRECT system design — Scores (plan vs actual per block); D-116.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

WEEKS = 8
HUNDRED = Decimal(100)


def quantize(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def weeks_before(today: date, count: int = WEEKS) -> list[date]:
    """Sundays of the ``count`` complete weeks before the current week, oldest first."""
    # Farm weeks start on Sunday (D-140), like the crop-plan rows they are compared with.
    this_sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    return [this_sunday - timedelta(weeks=n) for n in range(count, 0, -1)]


def week_score(planned: Decimal | None, actual: Decimal | None) -> Decimal | None:
    """None when nothing was planned for this item that week."""
    if planned is None:
        return None
    done = actual if actual is not None else Decimal(0)
    if planned == 0:
        return HUNDRED if done == 0 else Decimal(0)
    return max(Decimal(0), HUNDRED * (1 - abs(done - planned) / planned))


def mean(values: Iterable[Decimal | None]) -> Decimal | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return sum(present, Decimal(0)) / Decimal(len(present))


@dataclass(frozen=True)
class WeekPlan:
    week: date
    irrigation_mm: Decimal | None
    n: Decimal | None
    p: Decimal | None
    k: Decimal | None


@dataclass(frozen=True)
class WeekActual:
    irrigation_mm: Decimal | None
    n: Decimal | None
    p: Decimal | None
    k: Decimal | None


def water_week(plan: WeekPlan, actual: WeekActual) -> Decimal | None:
    return week_score(plan.irrigation_mm, actual.irrigation_mm)


def crop_week(plan: WeekPlan, actual: WeekActual) -> Decimal | None:
    return mean(
        [
            week_score(plan.n, actual.n),
            week_score(plan.p, actual.p),
            week_score(plan.k, actual.k),
        ]
    )


def soil_share(statuses: Sequence[str]) -> Decimal | None:
    counted = [s for s in statuses if s in ("ok", "irrigate_soon")]
    if not counted:
        return None
    ok = sum(1 for s in counted if s == "ok")
    return HUNDRED * Decimal(ok) / Decimal(len(counted))


def weighted(items: Sequence[tuple[Decimal | None, Decimal | None]]) -> Decimal | None:
    """(value, area) pairs: area-weighted when every valued item has an area, else plain mean."""
    valued = [(v, a) for v, a in items if v is not None]
    if not valued:
        return None
    if all(a is not None and a > 0 for _v, a in valued):
        total = sum((a for _v, a in valued), Decimal(0))  # type: ignore[misc]
        return sum((v * a for v, a in valued), Decimal(0)) / total  # type: ignore[operator]
    return mean(v for v, _a in valued)


def band(score: Decimal | None) -> str:
    """Design colours: 80 and above green, 65–79 amber, below 65 red."""
    if score is None:
        return "none"
    if score >= 80:
        return "green"
    if score >= 65:
        return "amber"
    return "red"
