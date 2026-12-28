"""Pure alert rules. No database and no I/O.

Each rule takes values AGRECT already calculates and returns candidate alerts.
No crop or stage temperature is invented: frost uses the frost definition (air
at 2 m at or below 0 °C) unless the grower set a frost threshold; heat runs only
when the grower set a heat threshold; every other limit is a user setting or an
existing calculated flag.

Source: AGRECT system design — Alerts.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.modules.operations import calc as operations_calc
from app.modules.pests import calc as pests_calc

# Frost definition: air temperature at 2 m at or below 0 °C (not a crop threshold).
FROST_DEFINITION_C = Decimal("0")
FORECAST_WINDOW = timedelta(hours=72)


@dataclass(frozen=True)
class Candidate:
    kind: str
    severity: str
    dedupe_key: str
    message_code: str
    params: dict[str, str | None]
    block_id: uuid.UUID | None = None
    # False for a grower rule set to once_per_event: a live alert is left untouched.
    refresh: bool = True


@dataclass(frozen=True)
class HourTemp:
    ts: datetime
    temp_c: Decimal | None


@dataclass(frozen=True)
class BlockBalance:
    block_id: uuid.UUID
    day: date
    irrigate_soon: bool
    depletion_mm: Decimal | None
    raw_mm: Decimal | None


@dataclass(frozen=True)
class MaintenanceItem:
    maintenance_id: uuid.UUID
    task: str
    machine: str
    due: bool
    overdue: bool
    next_due_h: Decimal | None
    next_due_date: date | None


@dataclass(frozen=True)
class SafetyWindow:
    operation_id: uuid.UUID
    block_id: uuid.UUID
    product: str
    reentry_until: datetime | None = None
    phi_clear_on: date | None = None


@dataclass(frozen=True)
class StockLevel:
    product_id: uuid.UUID
    product: str
    unit: str
    on_hand: Decimal
    min_stock: Decimal | None
    unit_mismatches: int = 0


@dataclass(frozen=True)
class TrapLevel:
    trap_id: uuid.UUID
    block_id: uuid.UUID
    trap: str
    pest: str
    threshold: Decimal | None
    latest_count: int | None
    latest_on: date | None


@dataclass(frozen=True)
class GensetProblem:
    """An unreviewed genset_problem capture on a pivot block with a linked genset (D-128)."""

    capture_id: uuid.UUID
    block_id: uuid.UUID
    block: str
    machine_id: uuid.UUID
    machine: str


@dataclass(frozen=True)
class AlertInputs:
    now: datetime
    today: date
    frost_threshold_c: Decimal | None
    heat_threshold_c: Decimal | None
    weather_stale_hours: int
    has_location: bool
    last_refresh: datetime | None
    hours: list[HourTemp] = field(default_factory=list)
    balances: list[BlockBalance] = field(default_factory=list)
    maintenance: list[MaintenanceItem] = field(default_factory=list)
    safety: list[SafetyWindow] = field(default_factory=list)
    stock: list[StockLevel] = field(default_factory=list)
    traps: list[TrapLevel] = field(default_factory=list)
    gensets: list[GensetProblem] = field(default_factory=list)


def _num(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _window(hours: Iterable[HourTemp], now: datetime) -> list[HourTemp]:
    end = now + FORECAST_WINDOW
    return sorted(
        (hour for hour in hours if hour.temp_c is not None and now < hour.ts <= end),
        key=lambda hour: hour.ts,
    )


def irrigate_soon(balances: Iterable[BlockBalance]) -> list[Candidate]:
    """One alert per block whose water balance flag is irrigate_soon (Dr ≥ RAW).

    Source: AGRECT system design — Alerts; flag from the water balance (D-054).
    """
    return [
        Candidate(
            kind="irrigate_soon",
            severity="warning",
            dedupe_key=f"irrigate_soon:{row.block_id}",
            message_code="alert.irrigate_soon",
            params={
                "date": row.day.isoformat(),
                "depletion_mm": _num(row.depletion_mm),
                "raw_mm": _num(row.raw_mm),
            },
            block_id=row.block_id,
        )
        for row in balances
        if row.irrigate_soon
    ]


def frost_forecast(
    hours: Iterable[HourTemp], now: datetime, threshold_c: Decimal | None
) -> list[Candidate]:
    """Forecast air temperature ≤ threshold within the next 72 h (threshold null → 0 °C).

    Source: AGRECT system design — Alerts; frost definition, or the grower's frost_c.
    """
    limit = FROST_DEFINITION_C if threshold_c is None else threshold_c
    cold = [
        hour for hour in _window(hours, now) if hour.temp_c is not None and hour.temp_c <= limit
    ]
    if not cold:
        return []
    minimum = min(hour.temp_c for hour in cold if hour.temp_c is not None)
    return [
        Candidate(
            kind="frost_forecast",
            severity="critical",
            dedupe_key="frost_forecast",
            message_code="alert.frost_forecast",
            params={
                "first_hour": cold[0].ts.isoformat(),
                "min_temp_c": _num(minimum),
                "threshold_c": _num(limit),
            },
        )
    ]


def heat_forecast(
    hours: Iterable[HourTemp], now: datetime, threshold_c: Decimal | None
) -> list[Candidate]:
    """Forecast air temperature ≥ the grower's heat threshold within 72 h; off when null.

    Source: AGRECT system design — Alerts; grower-entered heat_c (D-047).
    """
    if threshold_c is None:
        return []
    hot = [
        hour
        for hour in _window(hours, now)
        if hour.temp_c is not None and hour.temp_c >= threshold_c
    ]
    if not hot:
        return []
    maximum = max(hour.temp_c for hour in hot if hour.temp_c is not None)
    return [
        Candidate(
            kind="heat_forecast",
            severity="warning",
            dedupe_key="heat_forecast",
            message_code="alert.heat_forecast",
            params={
                "first_hour": hot[0].ts.isoformat(),
                "max_temp_c": _num(maximum),
                "threshold_c": _num(threshold_c),
            },
        )
    ]


def maintenance_due(items: Iterable[MaintenanceItem]) -> list[Candidate]:
    """Maintenance due by hours or date (equipment due logic, D-082); overdue is a warning.

    Source: AGRECT system design — Alerts; Equipment.
    """
    found: list[Candidate] = []
    for item in items:
        if not item.due and not item.overdue:
            continue
        found.append(
            Candidate(
                kind="maintenance_due",
                severity="warning" if item.overdue else "info",
                dedupe_key=f"maintenance_due:{item.maintenance_id}",
                message_code="alert.maintenance_overdue"
                if item.overdue
                else "alert.maintenance_due",
                params={
                    "task": item.task,
                    "machine": item.machine,
                    "next_due_h": _num(item.next_due_h),
                    "next_due_date": None
                    if item.next_due_date is None
                    else item.next_due_date.isoformat(),
                },
            )
        )
    return found


def reentry_active(windows: Iterable[SafetyWindow], now: datetime) -> list[Candidate]:
    """Operations whose re-entry interval ends in the future (now < end).

    Source: AGRECT system design — Alerts; operation safety (copied re-entry hours).
    """
    return [
        Candidate(
            kind="reentry_active",
            severity="warning",
            dedupe_key=f"reentry_active:{window.operation_id}",
            message_code="alert.reentry_active",
            params={"end": window.reentry_until.isoformat(), "product": window.product},
            block_id=window.block_id,
        )
        for window in windows
        if operations_calc.reentry_active(window.reentry_until, now)
    ]


def phi_active(windows: Iterable[SafetyWindow], today: date) -> list[Candidate]:
    """Operations whose pre-harvest interval has not ended (today < spray date + PHI).

    Harvest on spray date + PHI days is allowed (same boundary as the PHI warning).

    Source: AGRECT system design — Alerts; Calculation reference (preharvest_ok).
    """
    return [
        Candidate(
            kind="phi_active",
            severity="info",
            dedupe_key=f"phi_active:{window.operation_id}",
            message_code="alert.phi_active",
            params={"end_date": window.phi_clear_on.isoformat(), "product": window.product},
            block_id=window.block_id,
        )
        for window in windows
        if operations_calc.phi_active(window.phi_clear_on, today)
    ]


def low_stock(levels: Iterable[StockLevel]) -> list[Candidate]:
    """On hand < min_stock, in the product's unit; no alert when unit mismatches exist.

    Source: AGRECT system design — Alerts; grower-entered min_stock.
    """
    return [
        Candidate(
            kind="low_stock",
            severity="warning",
            dedupe_key=f"low_stock:{level.product_id}",
            message_code="alert.low_stock",
            params={
                "product": level.product,
                "unit": level.unit,
                "on_hand": _num(level.on_hand),
                "min_stock": _num(level.min_stock),
            },
        )
        for level in levels
        if level.min_stock is not None
        and level.unit_mismatches == 0
        and level.on_hand < level.min_stock
    ]


def pest_above_threshold(levels: Iterable[TrapLevel], today: date) -> list[Candidate]:
    """A trap whose latest count, taken in the last 7 days, is at or above the grower's threshold.

    Source: AGRECT system design — Pests; grower-entered trap threshold (D-114).
    """
    return [
        Candidate(
            kind="pest_above_threshold",
            severity="warning",
            dedupe_key=f"pest_above_threshold:{level.trap_id}",
            message_code="alert.pest_above_threshold",
            params={
                "trap": level.trap,
                "pest": level.pest,
                "count": None if level.latest_count is None else str(level.latest_count),
                "threshold": _num(level.threshold),
                "date": None if level.latest_on is None else level.latest_on.isoformat(),
            },
            block_id=level.block_id,
        )
        for level in levels
        if pests_calc.alert_due(level.latest_count, level.latest_on, level.threshold, today)
    ]


def weather_stale(
    has_location: bool, last_refresh: datetime | None, now: datetime, stale_hours: int
) -> list[Candidate]:
    """Last successful weather refresh older than ``stale_hours`` (or none yet, with a location).

    Source: AGRECT system design — Alerts; grower-entered weather_stale_hours.
    """
    if not has_location:
        return []
    if last_refresh is not None and now - last_refresh <= timedelta(hours=stale_hours):
        return []
    return [
        Candidate(
            kind="weather_stale",
            severity="warning",
            dedupe_key="weather_stale",
            message_code="alert.weather_stale",
            params={
                "last_refresh": None if last_refresh is None else last_refresh.isoformat(),
                "stale_hours": str(stale_hours),
            },
        )
    ]


def genset_problem(items: Iterable[GensetProblem]) -> list[Candidate]:
    """A genset problem noted from the field; live until the note is reviewed (D-128).

    Shown only to people with pivots_gensets; links to the genset's history.
    Source: AGRECT 12 Dec 2026 update, section 4 (gensets).
    """
    return [
        Candidate(
            kind="genset_problem",
            severity="warning",
            dedupe_key=f"genset_problem:{item.capture_id}",
            message_code="alert.genset_problem",
            params={
                "machine": item.machine,
                "machine_id": str(item.machine_id),
                "block": item.block,
                "capture_id": str(item.capture_id),
                "link": f"/team/machines/{item.machine_id}",
            },
            block_id=item.block_id,
        )
        for item in items
    ]


def evaluate(inputs: AlertInputs) -> list[Candidate]:
    """Every rule over one farm's inputs. Dedupe keys are unique within the result.

    Source: AGRECT system design — Alerts.
    """
    return [
        *irrigate_soon(inputs.balances),
        *frost_forecast(inputs.hours, inputs.now, inputs.frost_threshold_c),
        *heat_forecast(inputs.hours, inputs.now, inputs.heat_threshold_c),
        *maintenance_due(inputs.maintenance),
        *reentry_active(inputs.safety, inputs.now),
        *phi_active(inputs.safety, inputs.today),
        *low_stock(inputs.stock),
        *pest_above_threshold(inputs.traps, inputs.today),
        *genset_problem(inputs.gensets),
        *weather_stale(
            inputs.has_location, inputs.last_refresh, inputs.now, inputs.weather_stale_hours
        ),
    ]


# --- grower rules (D-100) ----------------------------------------------------------


@dataclass(frozen=True)
class HourValue:
    ts: datetime
    value: Decimal | None


@dataclass(frozen=True)
class RuleTest:
    condition: str  # above | below | between | reaches
    threshold: Decimal
    threshold_high: Decimal | None = None


@dataclass(frozen=True)
class RuleHit:
    value: Decimal
    at: datetime


def meets(test: RuleTest, value: Decimal) -> bool:
    """above: v > t; below: v < t; between: t ≤ v ≤ t_high; reaches: v ≥ t.

    Source: AGRECT system design — Alerts (grower rules); thresholds are the grower's.
    """
    if test.condition == "above":
        return value > test.threshold
    if test.condition == "below":
        return value < test.threshold
    if test.condition == "between":
        return test.threshold_high is not None and test.threshold <= value <= test.threshold_high
    return value >= test.threshold


def _run_value(test: RuleTest, run: list[HourValue]) -> Decimal:
    values = [hour.value for hour in run if hour.value is not None]
    if test.condition == "below":
        return min(values)
    if test.condition == "between":
        return values[0]
    return max(values)


def _meeting_runs(test: RuleTest, hours: list[HourValue]) -> list[list[HourValue]]:
    """Runs of consecutive hours (one hour apart) whose value meets the test."""
    runs: list[list[HourValue]] = []
    current: list[HourValue] = []
    for hour in hours:
        ok = hour.value is not None and meets(test, hour.value)
        follows = bool(current) and hour.ts - current[-1].ts == timedelta(hours=1)
        if ok and (follows or not current):
            current.append(hour)
            continue
        if current:
            runs.append(current)
        current = [hour] if ok else []
    if current:
        runs.append(current)
    return runs


def hourly_hit(
    test: RuleTest,
    hours: Iterable[HourValue],
    now: datetime,
    horizon_h: int | None,
    lasting_h: int | None,
) -> RuleHit | None:
    """An hourly parameter meeting the test for at least ``lasting_h`` consecutive hours.

    horizon None ("now"): the latest hour at or before now meets the test and so do the
    lasting_h − 1 hours before it, one hour apart. A horizon of H hours: the first run
    of forecast hours in (now, now + H] at least lasting_h long. ``at`` is the run's
    first hour; the value is the run's minimum (below), first value (between) or maximum.

    Source: AGRECT system design — Alerts (grower rules).
    """
    need = 1 if lasting_h is None else lasting_h
    ordered = sorted(hours, key=lambda hour: hour.ts)
    if horizon_h is None:
        past = [hour for hour in ordered if hour.ts <= now]
        if not past:
            return None
        runs = _meeting_runs(test, past)
        if not runs or runs[-1][-1] is not past[-1] or len(runs[-1]) < need:
            return None
        run = runs[-1]
        return RuleHit(value=_run_value(test, run), at=run[0].ts)
    end = now + timedelta(hours=horizon_h)
    ahead = [hour for hour in ordered if now < hour.ts <= end]
    for run in _meeting_runs(test, ahead):
        if len(run) >= need:
            return RuleHit(value=_run_value(test, run), at=run[0].ts)
    return None


def forecast_window(hours: Iterable[HourValue], now: datetime, horizon_h: int) -> list[HourValue]:
    """Forecast hours in (now, now + H] that carry a value."""
    end = now + timedelta(hours=horizon_h)
    return [hour for hour in hours if now < hour.ts <= end and hour.value is not None]


def total_hit(test: RuleTest, value: Decimal | None, at: datetime) -> RuleHit | None:
    """A single total (heat hours, forecast rain, degree days, chill) meeting the test."""
    if value is None or not meets(test, value):
        return None
    return RuleHit(value=value, at=at)
