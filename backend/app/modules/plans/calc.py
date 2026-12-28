"""Pure helpers for plans: week grid and actual nutrients (no database, Decimal only)."""

from datetime import date, timedelta
from decimal import Decimal

from app.modules.operations.calc import nutrient_applied_kg_ha


def monday_of(day: date) -> date:
    """Monday of the ISO week that contains ``day``."""
    return day - timedelta(days=day.weekday())


def season_weeks(start: date, season_year: int) -> list[date]:
    """Mondays from the week of ``start`` to the last week that starts in ``season_year``.

    The first row is the Monday of the start's week (it may fall in December of the previous
    year); the last row is the last Monday on or before 31 December of ``season_year``.
    """
    first = monday_of(start)
    last_day = date(season_year, 12, 31)
    weeks: list[date] = []
    current = first
    while current <= last_day:
        weeks.append(current)
        current += timedelta(days=7)
    return weeks


def same_iso_week(week_start: date, season_year: int) -> date | None:
    """Monday of the same ISO week number in ``season_year``; None when that year lacks the week."""
    iso_week = week_start.isocalendar().week
    try:
        return date.fromisocalendar(season_year, iso_week, 1)
    except ValueError:
        return None


def product_kg(
    total_qty: Decimal, total_unit: str, density_kg_l: Decimal | None = None
) -> Decimal | None:
    """Product mass in kg from an operation line total; None for counts.

    Liquids: kg = L × density_kg_l, the density the farm entered from the label. No density →
    None (not enough data); a density is never assumed. Same rule as pivot logs (D-128).
    """
    if total_unit == "kg":
        return total_qty
    if total_unit == "g":
        return total_qty / Decimal(1000)
    if total_unit in ("l", "ml") and density_kg_l is not None and density_kg_l > 0:
        litres = total_qty if total_unit == "l" else total_qty / Decimal(1000)
        return litres * density_kg_l
    return None


def line_nutrient_kg_ha(
    total_qty: Decimal,
    total_unit: str,
    area_ha: Decimal,
    content_pct: Decimal | None,
    density_kg_l: Decimal | None = None,
) -> Decimal | None:
    """Nutrient applied by one operation line, in kg/ha of the area worked.

    product_kg_ha = product kg ÷ area worked (ha); nutrient_kg_ha = product_kg_ha × content % ÷ 100.
    Returns None when the content is unknown, the product has no mass (a count, or a liquid
    without density), or the area is not positive.
    Source: AGRECT system design — Registry and record modules (Nutrient applied).
    """
    if content_pct is None or area_ha <= 0:
        return None
    kg = product_kg(total_qty, total_unit, density_kg_l)
    if kg is None:
        return None
    return nutrient_applied_kg_ha(kg / area_ha, content_pct / Decimal(100))


def add_optional(total: Decimal | None, value: Decimal | None) -> Decimal | None:
    """Sum that stays None until a first known value is added."""
    if value is None:
        return total
    return value if total is None else total + value
