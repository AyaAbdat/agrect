"""Grower alert rules, pure part: conditions, horizons, lasting hours (D-100)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.modules.alerts import calc

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
H = timedelta(hours=1)


def _test(condition: str, low: str, high: str | None = None) -> calc.RuleTest:
    return calc.RuleTest(condition, Decimal(low), None if high is None else Decimal(high))


def _hours(start: datetime, values: list[str | None]) -> list[calc.HourValue]:
    return [
        calc.HourValue(ts=start + index * H, value=None if value is None else Decimal(value))
        for index, value in enumerate(values)
    ]


@pytest.mark.parametrize(
    ("condition", "value", "expected"),
    [
        ("above", "5.1", True),
        ("above", "5", False),
        ("below", "4.9", True),
        ("below", "5", False),
        ("reaches", "5", True),
        ("reaches", "4.99", False),
    ],
)
def test_single_threshold_conditions(condition: str, value: str, expected: bool) -> None:
    assert calc.meets(_test(condition, "5"), Decimal(value)) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1.9", False), ("2", True), ("3", True), ("4", True), ("4.1", False)],
)
def test_between_is_inclusive(value: str, expected: bool) -> None:
    assert calc.meets(_test("between", "2", "4"), Decimal(value)) is expected


def test_now_uses_the_latest_hour_at_or_before_now() -> None:
    cold = _test("below", "0")
    # Past hours 09..12 then forecast 13..: only the 12:00 value counts for "now".
    hours = _hours(NOW - 3 * H, ["-3", "-2", "5", "-1", "-9", "-9"])
    hit = calc.hourly_hit(cold, hours, NOW, None, None)
    assert hit == calc.RuleHit(value=Decimal("-1"), at=NOW)
    warm_now = _hours(NOW - 3 * H, ["-3", "-2", "-1", "4", "-9"])
    assert calc.hourly_hit(cold, warm_now, NOW, None, None) is None
    assert calc.hourly_hit(cold, _hours(NOW + H, ["-5"]), NOW, None, None) is None


def test_now_with_lasting_counts_the_hours_before() -> None:
    cold = _test("below", "0")
    hours = _hours(NOW - 3 * H, ["4", "-1", "-2", "-3"])
    hit = calc.hourly_hit(cold, hours, NOW, None, 3)
    assert hit == calc.RuleHit(value=Decimal("-3"), at=NOW - 2 * H)
    assert calc.hourly_hit(cold, hours, NOW, None, 4) is None


def test_forecast_horizon_uses_forecast_hours_only() -> None:
    hot = _test("above", "30")
    # Hot now (12:00, not a forecast hour) and at 19:00.
    hours = _hours(NOW, ["35", "20", "20", "20", "20", "20", "20", "33"])
    assert calc.hourly_hit(hot, hours, NOW, 6, None) is None
    hit = calc.hourly_hit(hot, hours, NOW, 12, None)
    assert hit == calc.RuleHit(value=Decimal("33"), at=NOW + 7 * H)


@pytest.mark.parametrize(("horizon", "fires"), [(6, False), (12, False), (24, True), (48, True)])
def test_each_horizon_bounds_the_window(horizon: int, fires: bool) -> None:
    hours = _hours(NOW + H, ["10"] * 23 + ["-2"])  # the cold hour is now + 24 h
    hit = calc.hourly_hit(_test("below", "0"), hours, NOW, horizon, None)
    assert (hit is not None) is fires


def test_lasting_needs_consecutive_hours() -> None:
    cold = _test("below", "0")
    broken = _hours(NOW + H, ["-1", "-2", "3", "-1", "-1"])
    assert calc.hourly_hit(cold, broken, NOW, 24, 3) is None
    hit = calc.hourly_hit(cold, broken, NOW, 24, 2)
    # The first run long enough: 13:00–14:00, minimum −2.
    assert hit == calc.RuleHit(value=Decimal("-2"), at=NOW + H)
    # A missing hour (gap in time) or a missing value breaks a run.
    gap = [calc.HourValue(NOW + H, Decimal("-1")), calc.HourValue(NOW + 3 * H, Decimal("-1"))]
    assert calc.hourly_hit(cold, gap, NOW, 24, 2) is None
    unknown = _hours(NOW + H, ["-1", None, "-1"])
    assert calc.hourly_hit(cold, unknown, NOW, 24, 2) is None
    assert calc.hourly_hit(cold, _hours(NOW + H, ["-1", "-1", "-1"]), NOW, 24, 3) is not None


def test_lasting_run_must_fit_in_the_horizon() -> None:
    cold = _test("below", "0")
    hours = _hours(NOW + 6 * H, ["-1", "-1", "-1"])  # 18:00–20:00: one hour within 6 h
    assert calc.hourly_hit(cold, hours, NOW, 6, 2) is None
    assert calc.hourly_hit(cold, hours, NOW, 12, 2) is not None


def test_run_value_follows_the_condition() -> None:
    hours = _hours(NOW + H, ["3", "5", "4"])
    assert calc.hourly_hit(_test("above", "2"), hours, NOW, 6, None) == calc.RuleHit(
        Decimal("5"), NOW + H
    )
    assert calc.hourly_hit(_test("reaches", "3"), hours, NOW, 6, None) == calc.RuleHit(
        Decimal("5"), NOW + H
    )
    assert calc.hourly_hit(_test("below", "6"), hours, NOW, 6, None) == calc.RuleHit(
        Decimal("3"), NOW + H
    )
    assert calc.hourly_hit(_test("between", "3", "5"), hours, NOW, 6, None) == calc.RuleHit(
        Decimal("3"), NOW + H
    )


def test_forecast_window_and_totals() -> None:
    hours = _hours(NOW, ["1", "2", None, "4"])
    assert [hour.value for hour in calc.forecast_window(hours, NOW, 6)] == [
        Decimal("2"),
        Decimal("4"),
    ]
    assert calc.forecast_window(hours, NOW, 1) == [hours[1]]
    rain = _test("above", "5")
    assert calc.total_hit(rain, Decimal("6"), NOW) == calc.RuleHit(Decimal("6"), NOW)
    assert calc.total_hit(rain, Decimal("5"), NOW) is None
    assert calc.total_hit(rain, None, NOW) is None
