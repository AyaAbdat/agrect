"""Pure helpers for the audit records (no database, Decimal only)."""

from decimal import Decimal

from app.modules.plans.calc import product_kg


def nutrient_kg(
    total_qty: Decimal,
    total_unit: str,
    content_pct: Decimal | None,
    density_kg_l: Decimal | None = None,
) -> Decimal | None:
    """Nutrient mass applied by one operation line: product kg × content % ÷ 100.

    Liquids use the product's density from its label. None when the content is unknown, or the
    product is a count or a liquid without density.
    Source: AGRECT system design — Registry and record modules (Nutrient applied).
    """
    if content_pct is None:
        return None
    kg = product_kg(total_qty, total_unit, density_kg_l)
    if kg is None:
        return None
    return kg * content_pct / Decimal(100)


def area_weighted_kg_ha(total_kg: Decimal | None, area_ha: Decimal | None) -> Decimal | None:
    """Nutrient per hectare: Σ nutrient kg ÷ area (ha); None without a positive area."""
    if total_kg is None or area_ha is None or area_ha <= 0:
        return None
    return total_kg / area_ha
