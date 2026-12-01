"""Pure alert rules: each fires, does not fire, and its boundary."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.modules.alerts import calc

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
TODAY = date(2026, 1, 10)
BLOCK = uuid.uuid4()


def _hours(*points: tuple[float, str]) -> list[calc.HourTemp]:
    return [calc.HourTemp(ts=NOW + timedelta(hours=h), temp_c=Decimal(t)) for h, t in points]


# --- irrigate_soon -----------------------------------------------------------


def test_irrigate_soon_from_balance_flag() -> None:
    rows = [
        calc.BlockBalance(BLOCK, TODAY, True, Decimal("42"), Decimal("40")),
        calc.BlockBalance(uuid.uuid4(), TODAY, False, Decimal("10"), Decimal("40")),
    ]
    found = calc.irrigate_soon(rows)
    assert [c.dedupe_key for c in found] == [f"irrigate_soon:{BLOCK}"]
    assert found[0].block_id == BLOCK
    assert found[0].params == {"date": "2026-01-10", "depletion_mm": "42", "raw_mm": "40"}


def test_irrigate_soon_none_when_flag_off() -> None:
    assert calc.irrigate_soon([calc.BlockBalance(BLOCK, TODAY, False, None, None)]) == []


# --- frost / heat ---------------------------------------------------------------


def test_frost_fires_at_definition_with_first_hour_and_minimum() -> None:
    found = calc.frost_forecast(_hours((3, "2"), (10, "0"), (20, "-1.5"), (30, "1")), NOW, None)
    assert len(found) == 1
    assert found[0].severity == "critical"
    assert found[0].params["first_hour"] == (NOW + timedelta(hours=10)).isoformat()
    assert found[0].params["min_temp_c"] == "-1.5"
    assert found[0].params["threshold_c"] == "0"


def test_frost_boundary_and_window() -> None:
    # 0.1 above the definition: no frost.
    assert calc.frost_forecast(_hours((5, "0.1")), NOW, None) == []
    # Exactly at 72 h counts; beyond 72 h and past hours do not.
    assert calc.frost_forecast(_hours((72, "-1")), NOW, None) != []
    assert calc.frost_forecast(_hours((72.5, "-3")), NOW, None) == []
    assert calc.frost_forecast(_hours((-1, "-3"), (0, "-3")), NOW, None) == []


def test_frost_uses_grower_threshold() -> None:
    hours = _hours((5, "1.5"))
    assert calc.frost_forecast(hours, NOW, None) == []
    assert calc.frost_forecast(hours, NOW, Decimal("2")) != []


def test_heat_off_when_threshold_null() -> None:
    assert calc.heat_forecast(_hours((5, "48")), NOW, None) == []


def test_heat_fires_at_threshold_boundary() -> None:
    found = calc.heat_forecast(_hours((5, "38"), (6, "40")), NOW, Decimal("38"))
    assert found[0].params["max_temp_c"] == "40"
    assert found[0].params["first_hour"] == (NOW + timedelta(hours=5)).isoformat()
    assert calc.heat_forecast(_hours((5, "37.9")), NOW, Decimal("38")) == []


# --- maintenance ------------------------------------------------------------------


def _item(*, due: bool, overdue: bool) -> calc.MaintenanceItem:
    return calc.MaintenanceItem(uuid.uuid4(), "Oil", "T1", due, overdue, Decimal("1050"), None)


def test_maintenance_due_and_overdue() -> None:
    due = calc.maintenance_due([_item(due=True, overdue=False)])
    assert due[0].severity == "info"
    assert due[0].message_code == "alert.maintenance_due"
    over = calc.maintenance_due([_item(due=True, overdue=True)])
    assert over[0].severity == "warning"
    assert over[0].message_code == "alert.maintenance_overdue"
    assert calc.maintenance_due([_item(due=False, overdue=False)]) == []


# --- re-entry / PHI -----------------------------------------------------------------


def _window(**kwargs: object) -> calc.SafetyWindow:
    return calc.SafetyWindow(uuid.uuid4(), BLOCK, "Copper", **kwargs)  # type: ignore[arg-type]


def test_reentry_active_until_end() -> None:
    active = calc.reentry_active([_window(reentry_until=NOW + timedelta(minutes=1))], NOW)
    assert active[0].params == {
        "end": (NOW + timedelta(minutes=1)).isoformat(),
        "product": "Copper",
    }
    assert active[0].block_id == BLOCK
    # Ends exactly now: no longer active.
    assert calc.reentry_active([_window(reentry_until=NOW)], NOW) == []
    assert calc.reentry_active([_window()], NOW) == []


def test_phi_active_until_clear_date() -> None:
    active = calc.phi_active([_window(phi_clear_on=TODAY + timedelta(days=1))], TODAY)
    assert active[0].params == {"end_date": "2026-01-11", "product": "Copper"}
    # Harvest on spray date + PHI is allowed: not active on the clear date.
    assert calc.phi_active([_window(phi_clear_on=TODAY)], TODAY) == []


# --- low stock -----------------------------------------------------------------------


def _level(on_hand: str, min_stock: str | None, mismatches: int = 0) -> calc.StockLevel:
    return calc.StockLevel(
        uuid.uuid4(),
        "Copper",
        "l",
        Decimal(on_hand),
        None if min_stock is None else Decimal(min_stock),
        mismatches,
    )


def test_low_stock_fires_below_min_only() -> None:
    found = calc.low_stock([_level("4.5", "5")])
    assert found[0].params == {"product": "Copper", "unit": "l", "on_hand": "4.5", "min_stock": "5"}
    assert calc.low_stock([_level("5", "5")]) == []
    assert calc.low_stock([_level("0", None)]) == []


def test_low_stock_unit_mismatch_gives_no_alert() -> None:
    assert calc.low_stock([_level("1", "5", mismatches=1)]) == []


# --- weather stale ---------------------------------------------------------------------


def test_weather_stale_boundary() -> None:
    assert calc.weather_stale(True, NOW - timedelta(hours=6), NOW, 6) == []
    stale = calc.weather_stale(True, NOW - timedelta(hours=6, seconds=1), NOW, 6)
    assert stale[0].params["stale_hours"] == "6"
    assert calc.weather_stale(True, None, NOW, 6)[0].params["last_refresh"] is None
    assert calc.weather_stale(False, None, NOW, 6) == []


def test_evaluate_runs_every_rule() -> None:
    inputs = calc.AlertInputs(
        now=NOW,
        today=TODAY,
        frost_threshold_c=None,
        heat_threshold_c=None,
        weather_stale_hours=6,
        has_location=True,
        last_refresh=NOW,
        hours=_hours((5, "-2")),
        stock=[_level("1", "5")],
    )
    kinds = sorted(candidate.kind for candidate in calc.evaluate(inputs))
    assert kinds == ["frost_forecast", "low_stock"]
