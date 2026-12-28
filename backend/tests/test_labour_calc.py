"""Pure labour calculations (AGRECT system design — Labour)."""

from datetime import time
from decimal import Decimal

import pytest

from app.modules.labour import calc
from tests.vectors import VectorCase, load


def test_labour_hours_three_workers_six_hours() -> None:
    assert calc.labour_hours([(3, Decimal("6"))]) == Decimal("18")


def test_labour_hours_sums_entries() -> None:
    assert calc.labour_hours([(3, Decimal("6")), (2, Decimal("6"))]) == Decimal("30")


def test_labour_hours_empty_is_zero() -> None:
    assert calc.labour_hours([]) == Decimal("0")


def test_norm_over_two_operations() -> None:
    hours = calc.labour_hours([(3, Decimal("6"))]) + calc.labour_hours([(2, Decimal("6"))])
    area = Decimal("1.50") + Decimal("1.00")
    assert calc.labour_norm_h_per_ha(hours, area) == Decimal("12.0")


def test_norm_zero_area_is_none() -> None:
    assert calc.labour_norm_h_per_ha(Decimal("18"), Decimal("0")) is None


@pytest.mark.parametrize(
    ("entries", "code"),
    [
        ([(-1, Decimal("6"))], "labour.headcount_invalid"),
        ([(3, Decimal("-1"))], "labour.hours_invalid"),
        ([(3, Decimal("NaN"))], "labour.hours_invalid"),
    ],
)
def test_labour_hours_rejects_bad_input(entries: list[tuple[int, Decimal]], code: str) -> None:
    with pytest.raises(calc.CalcInputError) as exc:
        calc.labour_hours(entries)
    assert exc.value.code == code


@pytest.mark.parametrize("case", load("attendance"), ids=lambda case: case["id"])
def test_attendance_vectors(case: VectorCase) -> None:
    """Late, left early and hours worked (D-136), in minutes after midnight; no key = unknown."""

    def at(name: str) -> time | None:
        minutes = case["input"].get(name)
        return None if minutes is None else time(*divmod(int(minutes), 60))

    late = calc.is_late(at("arrival_min"), at("late_after_min"))
    early = calc.left_early(at("departure_min"), at("workday_end_min"))
    hours = calc.hours_worked(at("arrival_min"), at("departure_min"))
    got = {
        "late": None if late is None else str(int(late)),
        "early": None if early is None else str(int(early)),
        "hours": None if hours is None else str(hours),
    }
    assert {name: value for name, value in got.items() if value is not None} == case["expected"]


@pytest.mark.parametrize("departure", [time(8, 0), time(7, 59)])
def test_departure_must_follow_the_arrival(departure: time) -> None:
    with pytest.raises(calc.CalcInputError) as error:
        calc.hours_worked(time(8, 0), departure)
    assert error.value.code == "attendance.departure_before_arrival"
