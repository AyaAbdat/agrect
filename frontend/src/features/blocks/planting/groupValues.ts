import { decimalInput, plantingErrorKey } from "../errors"
import type { CropGroup, Planting } from "../types"
import {
  decimalWire,
  integerWire,
  submitDecimalMessage,
  submitIntegerMessage,
  submitYearMessage,
} from "../wizard/numbers"

/** What the planting step holds for the crop group's fields (D-134). Text as typed. */
export type GroupValues = {
  planting_year: string
  sowing_date: string
  seeding_rate_kg_ha: string
  planting_date_mode: "season" | "exact"
  planting_date: string
  forage_cycle: "" | "annual" | "perennial"
  establishment_year: string
  vegetable_setting: "" | "open_field" | "greenhouse"
  establishment: "" | "direct_seeding" | "transplanting"
  transplant_date: string
  /** Vegetables: plants per ha or spacing. Industrial crops: kg per ha or plants per ha. */
  amount: "rate" | "plants" | "spacing"
  plants_per_ha: string
  row_spacing_m: string
  plant_spacing_m: string
}

const text = (value: number | null | undefined) => (value == null ? "" : String(value))

export function initialGroupValues(planting: Planting | undefined, group: CropGroup | null): GroupValues {
  const typed = planting?.plants_per_ha != null
  return {
    planting_year: text(planting?.planting_year),
    sowing_date: planting?.sowing_date ?? "",
    seeding_rate_kg_ha: decimalInput(planting?.seeding_rate_kg_ha ?? null),
    planting_date_mode: planting?.planting_date_mode ?? "season",
    planting_date: planting?.planting_date ?? "",
    forage_cycle: planting?.forage_cycle ?? "",
    establishment_year: text(planting?.establishment_year),
    vegetable_setting: planting?.vegetable_setting ?? "",
    establishment: planting?.establishment ?? "",
    transplant_date: planting?.transplant_date ?? "",
    amount: typed ? "plants" : defaultAmount(group),
    plants_per_ha: text(planting?.plants_per_ha),
    row_spacing_m: decimalInput(planting?.row_spacing_m ?? null),
    plant_spacing_m: decimalInput(planting?.plant_spacing_m ?? null),
  }
}

/**
 * The values after picking a crop of another group: the year and sowing date stay, the rate and
 * spacing of the old crop do not. Going back to the saved group brings its saved values back.
 */
export function valuesForGroup(
  current: GroupValues,
  next: CropGroup,
  planting: Planting | undefined,
  savedGroup: CropGroup | null,
): GroupValues {
  if (next === savedGroup) return initialGroupValues(planting, next)
  return {
    ...initialGroupValues(undefined, next),
    planting_year: current.planting_year,
    sowing_date: current.sowing_date,
  }
}

function defaultAmount(group: CropGroup | null): GroupValues["amount"] {
  return group === "vegetable" ? "spacing" : "rate"
}

/** The date the planting year comes from, "" when none is filled in. */
export function yearDate(group: CropGroup, values: GroupValues): string {
  if (group === "tree_vine") return values.planting_date_mode === "exact" ? values.planting_date : ""
  if (group === "vegetable") {
    if (values.establishment === "transplanting") return values.transplant_date
    return values.establishment === "direct_seeding" ? values.sowing_date : ""
  }
  return values.sowing_date
}

export function isPerennialForage(group: CropGroup, values: GroupValues): boolean {
  return group === "forage" && values.forage_cycle === "perennial"
}

function hasSeedingRate(group: CropGroup, values: GroupValues): boolean {
  if (group === "vegetable") return values.establishment === "direct_seeding"
  if (group === "industrial") return values.amount === "rate"
  return group === "cereal" || group === "forage"
}

function hasPlants(group: CropGroup, values: GroupValues): boolean {
  if (group === "vegetable") return values.establishment === "transplanting" && values.amount === "plants"
  return group === "industrial" && values.amount === "plants"
}

function hasSpacing(group: CropGroup, values: GroupValues): boolean {
  return group === "vegetable" && values.establishment === "transplanting" && values.amount === "spacing"
}

/** Only the fields shown for this group and these choices; the server checks them again. */
export function groupPayload(group: CropGroup, values: GroupValues): Record<string, unknown> {
  const date = yearDate(group, values)
  const perennial = isPerennialForage(group, values)
  const year = values.planting_year.trim()
  const yearHidden = date !== "" || (perennial && values.establishment_year.trim() !== "")
  // With a date (or an establishment year) the server fills the year in.
  const body: Record<string, unknown> = { planting_year: yearHidden || year === "" ? null : year }
  if (group === "tree_vine") {
    body.planting_date_mode = values.planting_date_mode
    body.planting_date = date === "" ? null : date
    return body
  }
  if (group === "vegetable") {
    body.vegetable_setting = values.vegetable_setting || null
    body.establishment = values.establishment || null
    if (values.establishment === "transplanting") body.transplant_date = values.transplant_date || null
    if (values.establishment === "direct_seeding") body.sowing_date = values.sowing_date || null
  } else {
    body.sowing_date = values.sowing_date || null
  }
  if (group === "forage") {
    body.forage_cycle = values.forage_cycle || null
    if (perennial) body.establishment_year = values.establishment_year.trim() || null
  }
  if (hasSeedingRate(group, values)) body.seeding_rate_kg_ha = decimalWire(values.seeding_rate_kg_ha)
  if (hasPlants(group, values)) body.plants_per_ha = integerWire(values.plants_per_ha)
  if (hasSpacing(group, values)) {
    body.row_spacing_m = decimalWire(values.row_spacing_m)
    body.plant_spacing_m = decimalWire(values.plant_spacing_m)
  }
  return body
}

/** Field -> message key, for the fields shown. */
export function groupErrors(
  group: CropGroup,
  values: GroupValues,
  { yearRequired = false }: { yearRequired?: boolean } = {},
): Record<string, string> {
  const errors: Record<string, string> = {}
  const add = (field: string, message: string | null) => {
    if (message !== null) errors[field] = message
  }
  const now = new Date().getFullYear()
  if (isPerennialForage(group, values)) {
    add("establishment_year", submitYearMessage(values.establishment_year, now))
    if (yearRequired && values.establishment_year.trim() === "" && values.sowing_date === "") {
      errors.establishment_year = "blocks.errors.yearRequired"
    }
  } else if (yearDate(group, values) === "") {
    add("planting_year", submitYearMessage(values.planting_year, now))
    if (yearRequired && values.planting_year.trim() === "") {
      errors.planting_year = "blocks.errors.yearRequired"
    }
  }
  if (hasSeedingRate(group, values)) add("seeding_rate_kg_ha", submitDecimalMessage(values.seeding_rate_kg_ha))
  if (hasPlants(group, values)) add("plants_per_ha", submitIntegerMessage(values.plants_per_ha))
  if (hasSpacing(group, values)) {
    add("row_spacing_m", submitDecimalMessage(values.row_spacing_m))
    add("plant_spacing_m", submitDecimalMessage(values.plant_spacing_m))
  }
  return errors
}

/** The fields this component shows, so a server error can be placed next to one. */
const GROUP_FIELD_NAMES = new Set([
  "planting_year",
  "sowing_date",
  "seeding_rate_kg_ha",
  "planting_date",
  "establishment_year",
  "transplant_date",
  "plants_per_ha",
  "row_spacing_m",
  "plant_spacing_m",
])

/** Server field errors (plantings.0.x -> code) as messages for the group fields. */
export function serverGroupErrors(fields: Record<string, string>): Record<string, string> {
  const errors: Record<string, string> = {}
  for (const [field, code] of Object.entries(fields)) {
    const name = field.replace(/^plantings\.0\./, "")
    if (name !== field && GROUP_FIELD_NAMES.has(name)) errors[name] = plantingErrorKey(code)
  }
  return errors
}
