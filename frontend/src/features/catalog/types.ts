import type { ProductUnit } from "../journal/types"

export type CatalogSource = "timac" | "profert" | "preferred"
export type CatalogFilter = "preferred" | "timac" | "mixed"
export const CATALOG_TYPES = [
  "fertiliser",
  "biostimulant",
  "soil_amendment",
  "crop_protection",
  "biocontrol",
  "seed",
] as const
export type CatalogType = (typeof CATALOG_TYPES)[number]

export type CatalogProduct = {
  id: string
  name: string
  brand: string | null
  product_type: CatalogType
  category: string | null
  subcategory: string | null
  sources: CatalogSource[]
  has_image: boolean
}
export type CatalogProductList = { total: number; products: CatalogProduct[] }

export type CatalogPack = { size: string; unit: string; container: string | null; source: string }
export type CatalogDose = {
  crop: string | null
  target: string | null
  method: string | null
  value_min: string | null
  value_max: string | null
  unit: string | null
  value_raw: string | null
  stage: string | null
  notes: string | null
  source: string
  low_confidence: boolean
}
export type CatalogProductDetail = CatalogProduct & {
  formulation: string | null
  physical_form: string | null
  composition: {
    element: string
    value: string | null
    unit: string | null
    form: string | null
    source: string
    low_confidence: boolean
  }[]
  packaging: CatalogPack[]
  target_crops: string[]
  technology_claims: { text: string; text_en: string | null; marketing_claim: true }[]
  source_url: string | null
  country_source: string | null
  low_confidence_fields: string[]
  doses: CatalogDose[]
  doses_status: "ok" | "not_enough_data"
  source_rows: {
    source: CatalogSource
    name: string
    source_url: string | null
    country_source: string | null
  }[]
}

export type FromCatalogResult = {
  product_id: string
  product_name: string
  created: boolean
  qty: string
  unit: ProductUnit
}

const UNITS: Record<string, ProductUnit> = { kg: "kg", g: "g", l: "l", ml: "ml" }

/** The farm unit of a pack size as printed ("L", "mL", "kg"); null when it is no weight or volume. */
export function packUnit(unit: string): ProductUnit | null {
  return UNITS[unit.toLowerCase()] ?? null
}

/** Units that can be converted into each other (the server refuses the others). */
export function unitFamily(unit: ProductUnit): ProductUnit[] {
  if (unit === "kg" || unit === "g") return ["kg", "g"]
  if (unit === "l" || unit === "ml") return ["l", "ml"]
  return ["unit"]
}

/** The brand, unless it only repeats the product's own name. */
export function shownBrand(product: { name: string; brand: string | null }): string | null {
  const plain = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "")
  return product.brand === null || plain(product.brand) === plain(product.name) ? null : product.brand
}
