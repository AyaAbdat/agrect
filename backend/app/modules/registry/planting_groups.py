"""Which planting fields each crop group accepts (D-134). Pure rules: no database, no I/O."""

from collections.abc import Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.modules.catalog.models import CropGroup
from app.modules.registry.schemas import PlantingIn

FIELD_NOT_FOR_GROUP = "planting.field_not_for_group"

# Every group: variety, planting (sowing) year and area.
_COMMON = frozenset({"variety_id", "variety_text", "planting_year", "area_ha"})

_TREE_ONLY = frozenset(
    {
        "rootstock",
        "density_input",
        "tree_spacing_m",
        "trees_per_ha",
        "trees_count",
        "planting_date_mode",
        "planting_date",
    }
)

GROUP_FIELDS: Mapping[CropGroup, frozenset[str]] = {
    CropGroup.cereal: _COMMON | {"sowing_date", "seeding_rate_kg_ha"},
    CropGroup.tree_vine: _COMMON | _TREE_ONLY | {"row_spacing_m"},
    CropGroup.forage: _COMMON
    | {"forage_cycle", "sowing_date", "seeding_rate_kg_ha", "establishment_year"},
    CropGroup.vegetable: _COMMON
    | {
        "vegetable_setting",
        "establishment",
        "sowing_date",
        "seeding_rate_kg_ha",
        "transplant_date",
        "plants_per_ha",
        "row_spacing_m",
        "plant_spacing_m",
    },
    CropGroup.industrial: _COMMON | {"sowing_date", "seeding_rate_kg_ha", "plants_per_ha"},
}

# Accepted before a crop is chosen (drafts made before D-134 keep working).
_WITHOUT_CROP = _COMMON | {
    "rootstock",
    "density_input",
    "row_spacing_m",
    "tree_spacing_m",
    "trees_per_ha",
    "trees_count",
}

_DIRECT_SEEDING_ONLY = ("sowing_date", "seeding_rate_kg_ha")
_TRANSPLANTING_ONLY = ("transplant_date", "plants_per_ha", "row_spacing_m", "plant_spacing_m")

_FIRST_YEAR = 1950

# Largest value each column holds; not an agronomic limit.
_COLUMN_MAX: Mapping[str, Decimal] = {
    "seeding_rate_kg_ha": Decimal("999999.99"),
    "row_spacing_m": Decimal("9999.99"),
    "plant_spacing_m": Decimal("999.999"),
    "plants_per_ha": Decimal(2_147_483_647),
}
_PLACES = {"seeding_rate_kg_ha": 2, "row_spacing_m": 2, "plant_spacing_m": 3}


def cleared_on_group_change(old: CropGroup | None, new: CropGroup) -> frozenset[str]:
    """Planting fields to clear when the block's crop moves to another group.

    The variety, seeding rate and spacing describe the old crop, so only the year, the area and
    a sowing date the new group takes without further choices are kept. When no crop was chosen
    before, everything the new group accepts stays.
    """
    every = frozenset().union(*GROUP_FIELDS.values())
    if old is None:
        return every - GROUP_FIELDS[new]
    kept = {"planting_year", "area_ha"}
    if new != CropGroup.vegetable:  # there it needs direct seeding to be chosen
        kept |= {"sowing_date"} & GROUP_FIELDS[new]
    return every - kept


def _event_date(item: PlantingIn) -> date | None:
    return item.sowing_date or item.transplant_date or item.planting_date


def normalise(item: PlantingIn, group: CropGroup | None) -> PlantingIn:
    """The planting as it is stored: column precision, date mode and year filled in.

    - The year comes from the sowing, transplanting or planting date, else from the
      establishment year, when it was not sent.
    - Trees and vines are dated by season unless an exact date is given.
    """
    changes: dict[str, object] = {}
    for field, places in _PLACES.items():
        value = getattr(item, field)
        if field == "row_spacing_m" and group != CropGroup.vegetable:
            continue  # tree spacing keeps its own rules
        if value is not None and abs(value) <= _COLUMN_MAX[field]:
            quantum = Decimal(1).scaleb(-places)
            changes[field] = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if group == CropGroup.tree_vine and item.planting_date_mode is None:
        changes["planting_date_mode"] = "season" if item.planting_date is None else "exact"
    if item.planting_year is None:
        when = _event_date(item)
        changes["planting_year"] = item.establishment_year if when is None else when.year
    return item.model_copy(update=changes)


def _number_errors(item: PlantingIn, group: CropGroup) -> dict[str, str]:
    errors: dict[str, str] = {}
    for field, largest in _COLUMN_MAX.items():
        if field == "row_spacing_m" and group != CropGroup.vegetable:
            continue
        value = getattr(item, field)
        if value is None:
            continue
        if value <= 0:
            errors[field] = f"registry.{field}_must_be_positive"
        elif value > largest:
            errors[field] = "planting.value_too_large"
    return errors


def _date_errors(item: PlantingIn, today: date) -> dict[str, str]:
    errors: dict[str, str] = {}
    last_year = today.year + 1
    for field in ("sowing_date", "transplant_date", "planting_date"):
        value = getattr(item, field)
        if value is not None and not _FIRST_YEAR <= value.year <= last_year:
            errors[field] = "planting.date_out_of_range"
    if item.establishment_year is not None and not (
        _FIRST_YEAR <= item.establishment_year <= last_year
    ):
        errors["establishment_year"] = "planting.date_out_of_range"
    when = _event_date(item)
    if when is not None and item.planting_year is not None and item.planting_year != when.year:
        errors["planting_year"] = "planting.year_mismatch"
    return errors


def _choice_errors(item: PlantingIn, group: CropGroup) -> dict[str, str]:
    """Fields that only make sense with another choice of the same group."""
    errors: dict[str, str] = {}
    if item.planting_date is not None and item.planting_date_mode == "season":
        errors["planting_date"] = "planting.needs_exact_date"
    if item.establishment_year is not None and item.forage_cycle != "perennial":
        errors["establishment_year"] = "planting.needs_perennial"
    if group == CropGroup.vegetable:
        if item.establishment != "direct_seeding":
            for field in _DIRECT_SEEDING_ONLY:
                if getattr(item, field) is not None:
                    errors[field] = "planting.needs_direct_seeding"
        if item.establishment != "transplanting":
            for field in _TRANSPLANTING_ONLY:
                if getattr(item, field) is not None:
                    errors[field] = "planting.needs_transplanting"
        spacing = item.row_spacing_m is not None or item.plant_spacing_m is not None
        if item.plants_per_ha is not None and spacing:
            errors.setdefault("plants_per_ha", "planting.plants_or_spacing")
    if (
        group == CropGroup.industrial
        and item.plants_per_ha is not None
        and item.seeding_rate_kg_ha is not None
    ):
        errors["plants_per_ha"] = "planting.rate_or_plants"
    return errors


def planting_errors(item: PlantingIn, group: CropGroup | None, today: date) -> dict[str, str]:
    """Field -> error code for one planting. Empty optional fields are never an error."""
    allowed = _WITHOUT_CROP if group is None else GROUP_FIELDS[group]
    code = "planting.crop_required" if group is None else FIELD_NOT_FOR_GROUP
    foreign = {
        field: code
        for field in PlantingIn.model_fields
        if field not in allowed and getattr(item, field) is not None
    }
    if group is None:
        return foreign
    return {
        **_number_errors(item, group),
        **_date_errors(item, today),
        **_choice_errors(item, group),
        **foreign,
    }
