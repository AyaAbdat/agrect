import type { DoneBy } from "../team/types"

/** Center pivots (D-127): types of the /v1/blocks/{id}/pivot API. Numbers are Decimal strings. */

export type PivotDirection = "forward" | "reverse"

export type Pivot = {
  id: string
  block_id: string
  name: string
  default_direction: PivotDirection
  flow_l_s: string | null
  hour_meter_h: string | null
  hour_meter_set_at: string | null
  nozzle_count: number | null
  nozzle_type: string | null
  pressure_bar: string | null
  end_gun: boolean | null
  overhang_m: string | null
  fertigation_tank_l: string | null
  genset_machine_id: string | null
  version: number
  sources: { flow_l_s: "entered"; hour_meter_h: "entered" | "calculated" }
}

/** The body of PUT /pivot: the whole settings (the API replaces them). */
export type PivotWrite = {
  name: string
  default_direction: PivotDirection
  flow_l_s: string | null
  nozzle_count: string | null
  nozzle_type: string | null
  pressure_bar: string | null
  end_gun: boolean | null
  overhang_m: string | null
  fertigation_tank_l: string | null
  genset_machine_id: string | null
  reason?: string
}

export type CalibrationRow = { speed_pct: number; hours_per_circle: string }

export type Calibration = {
  rows: CalibrationRow[]
  version: number
  source: "entered"
}

export type SpeedLabel = "calibrated" | "estimated" | "not_enough_data"

export type PivotSpeed = {
  speed_pct: number
  hours_per_circle: string | null
  label: SpeedLabel
  mm_per_circle: string | null
  mm_per_h: string | null
  can_add_to_calibration: boolean
  source: "calculated"
}

export type PivotHistoryEntity = "pivot" | "pivot_calibration" | "pivot_hour_meter" | "pivot_hour_meter_log"

export type PivotHistoryRow = {
  id: string
  entity_type: PivotHistoryEntity
  version: number
  changed_fields: string[]
  diff: Record<string, [unknown, unknown]> | null
  reason: string | null
  user_id: string
  user_name: string | null
  changed_at: string
}

/* --- Pivot logs (D-128) --- */

export type PivotLogKind = "irrigation" | "fertigation"
export type CalcLabel = "calculated" | "not_enough_data"
export type LogUnit = "kg" | "l"

export type PivotLogProductWrite = { product_id: string; quantity: string; unit: LogUnit }

/** The body of POST/PATCH /pivot/logs and of /logs/preview (exactly one of hours or circles). */
export type PivotLogWrite = {
  kind: PivotLogKind
  date: string
  /** HH:MM on the log date in the farm's time zone (the server converts, not the browser). */
  start_time: string | null
  speed_pct: number
  direction: PivotDirection
  hours: string | null
  circles: string | null
  tank_fill_l: string | null
  notes: string | null
  done_by_worker_id?: string | null
  products: PivotLogProductWrite[]
}

export type PivotLogProductCalc = {
  product_id: string
  product_name: string
  quantity: string
  unit: LogUnit
  concentration_g_l: string | null
  concentration_label: CalcLabel
  n_kg_ha: string | null
  p2o5_kg_ha: string | null
  k2o_kg_ha: string | null
  nutrients_label: CalcLabel
}

export type PivotLogNutrients = {
  area_ha: string | null
  n_kg_ha: string | null
  p2o5_kg_ha: string | null
  k2o_kg_ha: string | null
  label: CalcLabel
}

export type PivotLogCalc = {
  entered: "hours" | "circles"
  hours: string | null
  circles: string | null
  hours_per_circle_used: string | null
  hours_label: SpeedLabel
  mm_applied: string | null
  mm_label: CalcLabel
  products: PivotLogProductCalc[]
  nutrients: PivotLogNutrients
}

export type PivotLog = PivotLogCalc & {
  id: string
  block_id: string
  pivot_id: string
  kind: PivotLogKind
  date: string
  start_at: string | null
  /** start_at as HH:MM in the farm's time zone, from the server. */
  start_time: string | null
  speed_pct: number
  direction: PivotDirection
  tank_fill_l: string | null
  notes: string | null
  done_by: DoneBy | null
  entered_by: string
  version: number
  created_at: string
}

export type PivotLogList = { logs: PivotLog[]; hour_meter_h: string | null }

/* --- Genset upkeep (D-128) --- */

export type UpkeepKind = "refuel" | "oil_change" | "parts" | "repair"

export type UpkeepEntry = {
  id: string
  machine_id: string
  kind: UpkeepKind
  date: string
  fuel_l: string | null
  engine_hours: string | null
  parts: string | null
  notes: string | null
  done_by: DoneBy | null
  entered_by: string
  version: number
  created_at: string
}

export type UpkeepList = { entries: UpkeepEntry[] }
