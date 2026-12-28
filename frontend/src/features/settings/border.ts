/** Farm border (D-126): points kept for editing; area and perimeter come from PostGIS. */

export type BorderSource = "walk" | "map" | "typed"

export type BorderPoint = {
  lat: string
  lon: string
  source: BorderSource
  accuracy_m: string | null
}

export type BorderMeasure = {
  area_ha: string
  perimeter_m: string
  source: "calculated"
}

export type FarmBorder = {
  points: BorderPoint[]
  area_ha: string | null
  perimeter_m: string | null
  source: "calculated"
  updated_at: string | null
  updated_by_name: string | null
  version: number
}

export function borderKey(farmId: string | null): (string | null)[] {
  return ["farm-border", farmId]
}

export function borderPath(farmId: string): string {
  return `/v1/farms/${farmId}/border`
}

/** Area with 2 decimals and perimeter in whole metres, Latin digits in every language. */
export function formatArea(value: string, lang: string): string {
  return new Intl.NumberFormat(`${lang}-u-nu-latn`, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value))
}

export function formatMetres(value: string, lang: string): string {
  return new Intl.NumberFormat(`${lang}-u-nu-latn`, { maximumFractionDigits: 0 }).format(
    Number(value),
  )
}

export function borderErrorKey(code: string | undefined): string {
  switch (code) {
    case "border.invalid_polygon":
      return "farmBorder.errors.invalidPolygon"
    case "border.too_few_points":
      return "farmBorder.errors.tooFew"
    case "border.too_many_points":
      return "farmBorder.errors.tooMany"
    case "border.coordinate_out_of_range":
      return "farmBorder.errors.outOfRange"
    default:
      return "farmBorder.errors.save"
  }
}
