import type {
  CaptureCategory,
  CaptureKind,
  CaptureReviewStatus,
} from "../captures/types"

export type SourceKind = "measured" | "estimated" | "calculated" | "entered"
export type JournalKind = "operation" | "irrigation" | "harvest" | "stage" | "capture"
export type OperationType =
  | "fertigation"
  | "foliar_application"
  | "crop_protection_spray"
  | "herbicide"
  | "pruning"
  | "shoot_cluster_thinning"
  | "growth_regulator"
  | "girdling"
  | "leaf_removal"
  | "cover_netting"
  | "tillage"
  | "sowing"
  | "nitrogen_application"
  | "other"
export type ProductKind = "fertiliser" | "crop_protection" | "seed" | "packaging" | "other"
export type ProductUnit = "kg" | "g" | "l" | "ml" | "unit"
export type RateBasis = "per_ha" | "per_100l" | "per_block"
export type JournalItem = {
  kind: JournalKind
  date: string
  title?: string | null
  details?: string | null
  link_id: string
  source: SourceKind | null
  operation_type: OperationType | null
  cost_dzd: string | null
  labour?: OperationLabour | null
  machines?: OperationMachine[]
  warnings: OperationWarning[]
  title_code?: string | null
  title_params?: Record<string, string | null | undefined> | null
  params?: Record<string, string | null | undefined> | null
  capture_kind?: CaptureKind | null
  category?: CaptureCategory | null
  review_status?: CaptureReviewStatus | null
  has_file?: boolean | null
  caption?: string | null
  block_id?: string | null
  row?: string | null
  position?: string | null
  version?: number | null
}
export type JournalList = { items: JournalItem[] }
export type StageAtBrief = {
  id: string
  code: string
  name: { fr: string; ar: string; en: string }
}
export type StageAt = {
  stage: StageAtBrief | null
  date: string | null
  label: "observed" | "predicted" | null
}
export type ReentryInfo = { until: string; product: string }
export type Product = {
  id: string
  farm_id: string
  name: string
  kind: ProductKind
  unit: ProductUnit
  active_ingredient: string | null
  nutrient_n_pct: string | null
  nutrient_p2o5_pct: string | null
  nutrient_k2o_pct: string | null
  /** From the product label, for L/ml products; null = unknown (D-128). */
  density_kg_l: string | null
  preharvest_interval_days: number | null
  reentry_h: number | null
  min_stock: string | null
  /** The catalogue product it was added from; null = the farm's own (D-137). */
  catalog_product_id: string | null
  custom: boolean
  version: number
  created_at: string
  updated_at: string
}
export type ProductList = { products: Product[] }
export type OperationProductLine = {
  id: string
  product_id: string
  product_name: string
  rate: string
  rate_unit: ProductUnit
  rate_basis: RateBasis
  water_l_ha: string | null
  total_qty: string
  total_unit: ProductUnit
  source: "calculated"
}
export type OperationSafety = {
  preharvest_interval_days: number | null
  reentry_h: number | null
}
export type OperationLabourWorker = {
  id: string
  name: string
}
export type OperationLabour = {
  workers: OperationLabourWorker[]
  headcount: number
  hours_each: string
  total_hours: string
  source: "calculated"
}
export type OperationMachine = {
  id: string
  name: string
  hours: string
  fuel_l: string | null
  work_rate_ha_h: string | null
  source: "calculated"
}
export type MachineRow = {
  key: string
  machine_id: string
  hours: string
  fuel_l: string
}
export type OperationWarning =
  | { code: "inputs.unit_mismatch"; product: string }
  | {
      code: "labour.worker_inactive"
      worker?: string | null
      worker_name?: string | null
      product?: string | null
    }
  | {
      code: "equipment.machine_in_repair"
      machine?: string | null
    }
export type Operation = {
  id: string
  farm_id: string
  block_id: string
  valve_ids: string[]
  type: OperationType
  date: string
  start_at: string | null
  duration_min: number | null
  workers_count: number | null
  target: string | null
  notes: string | null
  area_ha: string
  source: "calculated"
  products: OperationProductLine[]
  safety: OperationSafety | null
  labour: OperationLabour | null
  machines: OperationMachine[]
  cost_dzd: string | null
  warnings: OperationWarning[]
  version: number
  created_at: string
  updated_at: string
  done_by?: import("../team/types").DoneBy | null
  money_hidden?: boolean
}
export type OperationList = { operations: Operation[] }
export type OperationProductPreview = {
  total_qty: string
  total_unit: ProductUnit | null
  source: "calculated"
}
export type ProductRow = {
  key: string
  product_id: string
  rate: string
  rate_unit: ProductUnit
  rate_basis: RateBasis
  water_m3_ha: string
}
export type JournalViewTab = "crop" | "operation"
export type JournalTypeFilter =
  | "all"
  | "fertigation"
  | "treatment"
  | "foliar"
  | "irrigation"
  | "weed"
  | "pruning"
  | "thinning"
  | "harvest"
  | "stages"
  | "scouting"
  | "waiting_review"
  | "more"