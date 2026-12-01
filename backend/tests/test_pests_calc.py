"""Trap arithmetic: window, trend, days above, status, alert age (D-114)."""

from datetime import date, timedelta
from decimal import Decimal

from app.modules.pests import calc

TODAY = date(2026, 6, 15)


def _day(offset: int) -> date:
    return TODAY - timedelta(days=offset)


def test_window_is_fourteen_days_oldest_first() -> None:
    days = calc.window(TODAY)
    assert len(days) == 14
    assert days[0] == _day(13)
    assert days[-1] == TODAY


def test_trend_compares_last_seven_with_previous_seven() -> None:
    # earlier mean (4 + 6) / 2 = 5; recent mean (6 + 9) / 2 = 7.5 → +50.0 %
    counts = {_day(12): 4, _day(9): 6, _day(5): 6, _day(0): 9}
    assert calc.trend_pct(counts, TODAY) == Decimal("50.0")
    assert calc.trend_pct({_day(1): 3}, TODAY) is None
    assert calc.trend_pct({_day(10): 0, _day(1): 3}, TODAY) is None


def test_summary_status_and_days_above() -> None:
    counts = {_day(20): 40, _day(8): 12, _day(3): 5, _day(0): 10}
    summary = calc.summarise(counts, TODAY, Decimal("10"))
    assert summary.latest_count == 10
    assert summary.count_today == 10
    assert summary.days_above == 2  # day -8 (12) and today (10); day -20 is outside the window
    assert summary.status == "above"
    assert calc.summarise(counts, TODAY, None).status == "no_threshold"
    assert calc.summarise({}, TODAY, Decimal("1")).status == "no_count"
    assert calc.summarise({_day(2): 3}, TODAY, Decimal("4")).status == "below"


def test_alert_only_for_a_recent_count_at_or_above_threshold() -> None:
    assert calc.alert_due(10, _day(6), Decimal("10"), TODAY)
    assert not calc.alert_due(10, _day(7), Decimal("10"), TODAY)
    assert not calc.alert_due(9, TODAY, Decimal("10"), TODAY)
    assert not calc.alert_due(10, TODAY, None, TODAY)
