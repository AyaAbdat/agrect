"""Pure pivot calculations (AGRECT 12 Dec 2026 update, section 4) against shared vectors."""

from decimal import Decimal

import pytest

from app.modules.pivots import calc
from tests.vectors import D, assert_matches, load

CASES = {case["id"]: case for case in load("pivot")}
# Vector values are numbers only; the label each hours case must give is kept here.
LABELS = {"pivot.hours_estimated": "estimated", "pivot.hours_calibrated": "calibrated"}


@pytest.mark.parametrize("case_id", ["pivot.hours_estimated", "pivot.hours_calibrated"])
def test_hours_per_circle_vectors(case_id: str) -> None:
    case = CASES[case_id]
    given = case["input"]
    table = [(D(given["calibration_speed_pct"]), D(given["calibration_hours_per_circle"]))]
    hours, label = calc.hours_per_circle(D(given["speed_pct"]), table)
    assert hours is not None
    assert_matches(hours, case["expected"]["hours_per_circle"])
    assert label == LABELS[case_id]


def test_pluviometry_vector() -> None:
    case = CASES["pivot.pluviometry"]
    given = case["input"]
    flow, area = D(given["flow_l_s"]), D(given["area_m2"])
    per_circle = calc.pluviometry_mm_per_circle(flow, D(given["hours_per_circle"]), area)
    assert_matches(per_circle, case["expected"]["mm_per_circle"])
    assert_matches(calc.pluviometry_mm_per_h(flow, area), case["expected"]["mm_per_h"])


def test_mm_applied_vector() -> None:
    case = CASES["pivot.mm_applied"]
    given = case["input"]
    out = calc.mm_applied(D(given["circles"]), D(given["mm_per_circle"]))
    assert_matches(out, case["expected"]["mm_applied"])


def test_concentration_vector() -> None:
    case = CASES["pivot.concentration_g_l"]
    given = case["input"]
    out = calc.concentration_g_l(D(given["product_kg"]), D(given["tank_l"]))
    assert_matches(out, case["expected"]["concentration_g_l"])


def test_nutrient_vector() -> None:
    case = CASES["pivot.nutrient_kg_ha"]
    given = case["input"]
    out = calc.nutrient_kg_ha(D(given["product_kg"]), D(given["analysis_pct"]), D(given["area_ha"]))
    assert_matches(out, case["expected"]["nutrient_kg_ha"])


def test_log_calcs_refuse_bad_inputs() -> None:
    for call, code in (
        (lambda: calc.mm_applied(Decimal("0"), Decimal("4")), "pivot.circles_must_be_positive"),
        (
            lambda: calc.concentration_g_l(Decimal("5"), Decimal("0")),
            "pivot.tank_l_must_be_positive",
        ),
        (
            lambda: calc.nutrient_kg_ha(Decimal("5"), Decimal("101"), Decimal("1")),
            "pivot.analysis_pct_must_be_positive",
        ),
        (
            lambda: calc.nutrient_kg_ha(Decimal("5"), Decimal("10"), Decimal("0")),
            "pivot.area_ha_must_be_positive",
        ),
    ):
        with pytest.raises(calc.CalcInputError) as raised:
            call()
        assert raised.value.code == code
    assert calc.nutrient_kg_ha(Decimal("5"), Decimal("0"), Decimal("1")) == Decimal("0")


def test_empty_table_is_not_enough_data() -> None:
    assert calc.hours_per_circle(50, []) == (None, "not_enough_data")


def test_nearest_row_is_used_and_faster_row_wins_a_tie() -> None:
    table = [(40, Decimal("30")), (80, Decimal("15"))]
    # 70 % is nearest to 80 %: 15 × 80 / 70.
    hours, label = calc.hours_per_circle(70, table)
    assert label == "estimated"
    assert hours == Decimal("15") * 80 / 70
    # 60 % is 20 from both rows: the faster (80 %) row is used.
    tie, _ = calc.hours_per_circle(60, table)
    assert tie == Decimal("15") * 80 / 60


def test_circles_and_hours_are_inverse() -> None:
    assert calc.circles(Decimal("30"), Decimal("12")) == Decimal("2.5")
    assert calc.hours(Decimal("2.5"), Decimal("12")) == Decimal("30.0")


@pytest.mark.parametrize(
    ("call", "code"),
    [
        (
            lambda: calc.hours_per_circle(0, [(100, Decimal("12"))]),
            "pivot.speed_pct_must_be_positive",
        ),
        (
            lambda: calc.hours_per_circle(50, [(100, Decimal("0"))]),
            "pivot.hours_per_circle_must_be_positive",
        ),
        (
            lambda: calc.pluviometry_mm_per_circle(Decimal("-1"), Decimal("12"), Decimal("1")),
            "pivot.flow_l_s_must_be_positive",
        ),
        (
            lambda: calc.pluviometry_mm_per_h(Decimal("50"), Decimal("0")),
            "pivot.area_m2_must_be_positive",
        ),
        (lambda: calc.circles(Decimal("0"), Decimal("12")), "pivot.hours_must_be_positive"),
        (
            lambda: calc.hours(Decimal("1"), Decimal("NaN")),
            "pivot.hours_per_circle_must_be_positive",
        ),
    ],
)
def test_non_positive_inputs_are_refused(call, code: str) -> None:
    with pytest.raises(calc.CalcInputError) as raised:
        call()
    assert raised.value.code == code


def test_calc_never_rounds() -> None:
    """Full Decimal precision comes out of calc; rounding is done when building the response."""
    hours, _ = calc.hours_per_circle(7, [(3, Decimal("10"))])
    assert hours == Decimal("10") * 3 / 7
    assert hours is not None and len(hours.as_tuple().digits) > 20
    per_h = calc.pluviometry_mm_per_h(Decimal("1"), Decimal("3"))
    assert per_h == Decimal("3600") / 3 and per_h == Decimal("1200")
    per_circle = calc.pluviometry_mm_per_circle(Decimal("1"), Decimal("1"), Decimal("7"))
    assert per_circle == Decimal("3600") / 7


def test_liquid_product_vectors_use_the_label_density() -> None:
    case = CASES["pivot.product_kg_liquid"]
    given = case["input"]
    out = calc.product_kg(D(given["quantity_l"]), "l", D(given["density_kg_l"]))
    assert_matches(out, case["expected"]["product_kg"])
    # Without a label density there is no mass: the caller reports not_enough_data.
    assert calc.product_kg(D(given["quantity_l"]), "l", None) is None

    case = CASES["pivot.concentration_g_l_liquid"]
    given = case["input"]
    kg = calc.product_kg(D(given["quantity_l"]), "l", D(given["density_kg_l"]))
    assert kg is not None
    out = calc.concentration_g_l(kg, D(given["tank_l"]))
    assert_matches(out, case["expected"]["concentration_g_l"])

    case = CASES["pivot.nutrient_kg_ha_liquid"]
    given = case["input"]
    kg = calc.product_kg(D(given["quantity_l"]), "l", D(given["density_kg_l"]))
    assert kg is not None
    out = calc.nutrient_kg_ha(kg, D(given["analysis_pct"]), D(given["area_ha"]))
    assert_matches(out, case["expected"]["nutrient_kg_ha"])


def test_product_kg_refuses_bad_density() -> None:
    with pytest.raises(calc.CalcInputError):
        calc.product_kg(D("10"), "l", D("0"))
    with pytest.raises(calc.CalcInputError):
        calc.product_kg(D("10"), "unit", None)
