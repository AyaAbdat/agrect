"""Pure helpers for plans: week grid and actual nutrients (no database, Decimal only)."""

from datetime import date, timedelta
from decimal import Decimal

from app.modules.operations.calc import nutrient_applied_kg_ha


def week_of(day: date) -> date:
    """Sunday that starts the farm week containing ``day`` (weeks run Sunday–Saturday, D-140)."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


# Kept for callers that still name it by its old meaning.
monday_of = week_of


def season_weeks(start: date, last_day: date) -> list[date]:
    """Week starts (Sundays) of the weeks from ``start`` to ``last_day`` (the block's season).

    A week belongs to the season its middle day (Wednesday) falls in (D-142), so two seasons
    never share a week.
    """
    weeks: list[date] = []
    current = week_of(start)
    if current + timedelta(days=3) < start:
        current += timedelta(days=7)
    while current + timedelta(days=3) <= last_day:
        weeks.append(current)
        current += timedelta(days=7)
    return weeks


def same_week_next_season(week_start: date) -> date:
    """The week holding the same calendar day one year later (29 February → 28 February)."""
    try:
        moved = week_start.replace(year=week_start.year + 1)
    except ValueError:
        moved = week_start.replace(year=week_start.year + 1, day=28)
    return week_of(moved)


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
