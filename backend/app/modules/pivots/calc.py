"""Pure center-pivot calculations (D-127). No database and no I/O; Decimal only.

Source: AGRECT 12 Dec 2026 update, section 4.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from typing import Literal

SECONDS_PER_HOUR = Decimal("3600")

HoursLabel = Literal["calibrated", "estimated", "not_enough_data"]


class CalcInputError(ValueError):
    """A pivot input is missing, non-finite, zero or negative."""

    def __init__(self, field: str) -> None:
        self.field = field
        self.code = f"pivot.{field}_must_be_positive"
        super().__init__(self.code)


def _positive(value: Decimal | int, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal | int):
        raise CalcInputError(field)
    number = Decimal(value)
    if not number.is_finite() or number <= 0:
        raise CalcInputError(field)
    return number


def hours_per_circle(
    speed_pct: Decimal | int, calibration: Sequence[tuple[Decimal | int, Decimal]]
) -> tuple[Decimal | None, HoursLabel]:
    """Hours for one full circle at a speed setting, from the pivot's calibration table.

    Exact row for speed_pct -> (hours, "calibrated").
    Otherwise the nearest calibrated row c (smallest |c.pct - speed_pct|, the faster row on a
    tie): hours = c.hours × c.pct / speed_pct, label "estimated" (time × speed ≈ constant).
    Empty table -> (None, "not_enough_data").

    Source: AGRECT 12 Dec 2026 update, section 4.
    """
    speed = _positive(speed_pct, "speed_pct")
    rows = [
        (_positive(pct, "speed_pct"), _positive(hours, "hours_per_circle"))
        for pct, hours in calibration
    ]
    if not rows:
        return None, "not_enough_data"
    for pct, hours in rows:
        if pct == speed:
            return hours, "calibrated"
    pct, hours = min(rows, key=lambda row: (abs(row[0] - speed), -row[0]))
    return hours * pct / speed, "estimated"


def pluviometry_mm_per_circle(
    flow_l_s: Decimal, hours_per_circle: Decimal, area_m2: Decimal
) -> Decimal:
    """Water applied by one circle (mm) = flow_l_s × 3600 × hours_per_circle / area_m2.

    1 L spread on 1 m² is 1 mm of water.
    Source: AGRECT 12 Dec 2026 update, section 4.
    """
    flow = _positive(flow_l_s, "flow_l_s")
    hours = _positive(hours_per_circle, "hours_per_circle")
    area = _positive(area_m2, "area_m2")
    return flow * SECONDS_PER_HOUR * hours / area


def pluviometry_mm_per_h(flow_l_s: Decimal, area_m2: Decimal) -> Decimal:
    """Average application rate over the circle (mm/h) = flow_l_s × 3600 / area_m2.

    1 L spread on 1 m² is 1 mm of water.
    Source: AGRECT 12 Dec 2026 update, section 4.
    """
    flow = _positive(flow_l_s, "flow_l_s")
    area = _positive(area_m2, "area_m2")
    return flow * SECONDS_PER_HOUR / area


def circles(hours: Decimal, hours_per_circle: Decimal) -> Decimal:
    """Circles turned = hours / hours_per_circle.

    Source: AGRECT 12 Dec 2026 update, section 4.
    """
    return _positive(hours, "hours") / _positive(hours_per_circle, "hours_per_circle")


def hours(circles: Decimal, hours_per_circle: Decimal) -> Decimal:
    """Run hours = circles × hours_per_circle.

    Source: AGRECT 12 Dec 2026 update, section 4.
    """
    return _positive(circles, "circles") * _positive(hours_per_circle, "hours_per_circle")


def mm_applied(circles: Decimal, mm_per_circle: Decimal) -> Decimal:
    """Water applied by a run (mm) = circles × mm_per_circle.

    Source: AGRECT 12 Dec 2026 update, section 4 (pivot logs, D-128).
    """
    return _positive(circles, "circles") * _positive(mm_per_circle, "mm_per_circle")


def concentration_g_l(product_kg: Decimal, tank_l: Decimal) -> Decimal:
    """Fertigation tank concentration (g/L) = product_kg × 1000 / tank_l.

    A product entered in litres needs its density to give kg; without it the caller reports
    not_enough_data instead of calling this.
    Source: AGRECT 12 Dec 2026 update, section 4 (pivot logs, D-128).
    """
    return _positive(product_kg, "product_kg") * Decimal(1000) / _positive(tank_l, "tank_l")


def nutrient_kg_ha(product_kg: Decimal, analysis_pct: Decimal, area_ha: Decimal) -> Decimal:
    """Nutrient applied per hectare (kg/ha) = product_kg × analysis_pct / 100 / area_ha.

    analysis_pct is the product's N, P2O5 or K2O content in % (0 gives 0 kg/ha).
    Source: AGRECT 12 Dec 2026 update, section 4 (pivot logs, D-128).
    """
    kg = _positive(product_kg, "product_kg")
    if isinstance(analysis_pct, bool) or not isinstance(analysis_pct, Decimal | int):
        raise CalcInputError("analysis_pct")
    pct = Decimal(analysis_pct)
    if not pct.is_finite() or pct < 0 or pct > 100:
        raise CalcInputError("analysis_pct")
    return kg * pct / Decimal(100) / _positive(area_ha, "area_ha")


def product_kg(quantity: Decimal, unit: str, density_kg_l: Decimal | None) -> Decimal | None:
    """Product mass (kg) of a fertigation line.

    kg lines are kg already; L lines: kg = L × density_kg_l (density from the product label).
    No density → None (the caller reports not_enough_data); a density is never assumed.
    Source: AGRECT 12 Dec 2026 update, section 4 (pivot logs, D-128).
    """
    amount = _positive(quantity, "quantity")
    if unit == "kg":
        return amount
    if unit == "l":
        if density_kg_l is None:
            return None
        return amount * _positive(density_kg_l, "density_kg_l")
    raise CalcInputError("unit")


# Costs of making the water move: what "DZD per mm" divides (seed, fertiliser, sprays, tractor
# work and bought water are left out). Source: AGRECT 12 Dec 2026 update, section 4 (D-132).
RUNNING_SOURCES = frozenset({"diesel", "genset", "labour"})


def running_cost(totals_dzd: Mapping[str, Decimal]) -> Decimal:
    """Running cost (DZD) = diesel + genset + labour of the period's totals by source.

    Source: AGRECT 12 Dec 2026 update, section 4 (pivot costs, D-132).
    """
    return sum((dzd for source, dzd in totals_dzd.items() if source in RUNNING_SOURCES), Decimal(0))


def cost_per_mm(running_dzd: Decimal, mm: Decimal) -> Decimal:
    """Running cost per mm of water (DZD/mm) = running_dzd / total mm applied.

    Source: AGRECT 12 Dec 2026 update, section 4 (pivot costs, D-132).
    """
    if not isinstance(running_dzd, Decimal) or not running_dzd.is_finite() or running_dzd < 0:
        raise CalcInputError("running_dzd")
    return running_dzd / _positive(mm, "mm")


def diesel_l_h(fuel_l: Decimal, hours: Decimal) -> Decimal:
    """Diesel use (L/h) = refuel litres in the period / run hours in the period.

    Source: AGRECT 12 Dec 2026 update, section 4 (pivot costs, D-132).
    """
    return _positive(fuel_l, "fuel_l") / _positive(hours, "hours")


def genset_share(pivot_hours: Decimal, all_hours: Decimal) -> Decimal:
    """Part (0 to 1) of a shared genset's litres for one pivot = its hours / all pivots' hours.

    Source: D-132 (a genset that powers several pivots; the litres are counted once).
    """
    total = _positive(all_hours, "hours")
    if not isinstance(pivot_hours, Decimal) or not 0 <= pivot_hours <= total:
        raise CalcInputError("hours")
    return pivot_hours / total


@dataclass(frozen=True)
class GensetRun:
    """One pivot run on a genset: start (epoch seconds), hours and the stored DZD per hour."""

    pivot: str
    start_s: int
    hours: Decimal
    dzd_per_h: Decimal | None


def genset_running_cost(runs: Sequence[GensetRun]) -> tuple[Decimal, Decimal]:
    """Running cost (DZD) of one genset, and its hours without any rate.

    Cost = sum over the time the genset ran of hours x DZD/h. Time when it powers several
    pivots at once counts once. One pivot's runs never overlap: a run entered before the
    previous one ended starts when that one ends, so a genset with one pivot runs exactly the
    logged hours. When runs at the same moment stored different rates, the latest started
    run that has one gives the rate.

    Source: D-133 (a genset that powers several pivots at the same time).
    """
    spans: list[tuple[Decimal, Decimal, Decimal | None]] = []
    ends: dict[str, Decimal] = {}
    for run in sorted(runs, key=lambda row: row.start_s):
        begin = max(Decimal(run.start_s), ends.get(run.pivot, Decimal(run.start_s)))
        ends[run.pivot] = begin + _positive(run.hours, "hours") * 3600
        spans.append((begin, ends[run.pivot], run.dzd_per_h))
    spans.sort(key=lambda span: span[0])
    marks = sorted({mark for begin, end, _rate in spans for mark in (begin, end)})
    cost_s = unpriced_s = Decimal(0)
    active: list[tuple[Decimal, Decimal, Decimal | None]] = []
    waiting = 0
    for mark, following in pairwise(marks):
        active = [span for span in active if span[1] > mark]
        while waiting < len(spans) and spans[waiting][0] <= mark:
            active.append(spans[waiting])
            waiting += 1
        if not active:
            continue
        rate = next((span[2] for span in reversed(active) if span[2] is not None), None)
        if rate is None:
            unpriced_s += following - mark
        else:
            cost_s += (following - mark) * rate
    return cost_s / 3600, unpriced_s / 3600


def split_by_hours(total_dzd: Decimal, hours: Sequence[Decimal]) -> list[Decimal]:
    """Split an amount by run hours: part = total_dzd x hours / all hours, to the centime.

    Each part is the difference of two rounded running totals, so the parts always add up to
    the rounded total and nothing is lost or counted twice.

    Source: D-133 (shared genset: diesel and running cost by run-hour share).
    """
    all_hours = _positive(sum(hours, Decimal(0)), "hours")
    if any(value < 0 for value in hours):
        raise CalcInputError("hours")
    parts: list[Decimal] = []
    done = before = Decimal(0)
    for value in hours:
        done += value
        upto = (total_dzd * done / all_hours).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        parts.append(upto - before)
        before = upto
    return parts
