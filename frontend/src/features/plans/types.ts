export type PlansTab = "crop-plan" | "ipm" | "maintenance" | "protocols" | "season-review"

export type CropPlanStart = "stages" | "copy_last" | "empty"

export type CropPlanWeekPlan = {
  stage_code: string | null
  irrigation_mm: string | null
  n_kg_ha: string | null
  p_kg_ha: string | null
  k_kg_ha: string | null
  treatments: string | null
  notes: string | null
}

export type CropPlanWeekActual = {
  irrigation_mm: string | null
  n_kg_ha: string | null
  p_kg_ha: string | null
  k_kg_ha: string | null
  treatments: string[]
  stage_confirmed: string | null
}

export type CropPlanWeek = {
  week_start: string
  plan: CropPlanWeekPlan
  actual: CropPlanWeekActual
}

export type CropPlanOut = {
  id?: string
  block_id?: string
  season_year?: number
  weeks: CropPlanWeek[]
  version: number
}

export type PlanDeviation = {
  id?: string
  date?: string | null
  changed_at?: string | null
  what_changed?: string | string[] | null
  changed_fields?: string[] | null
  reason?: string | null
  item_name?: string | null
  who?: string | null
  user_name?: string | null
  user_email?: string | null
  week_start?: string | null
}

export type PlanDeviationsResponse =
  | PlanDeviation[]
  | { deviations?: PlanDeviation[]; items?: PlanDeviation[] }

export type MaintenanceWorkOrder = {
  status: string
  id: string
}

export type MaintenancePlanItem = {
  id?: string
  equipment: string
  equipment_id?: string | null
  kind: string
  interval: string | null
  last_done: string | null
  next_due: string | null
  overdue?: boolean
  owner: string | null
  work_order: MaintenanceWorkOrder | null
  block_id?: string | null
  task?: string
  interval_days?: number | null
  version?: number
  editable?: boolean
}

export type MaintenancePlanResponse =
  | MaintenancePlanItem[]
  | { items?: MaintenancePlanItem[]; maintenance_plan?: MaintenancePlanItem[] }

export function normalizeDeviations(data: PlanDeviationsResponse | undefined): PlanDeviation[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  if (Array.isArray(data.deviations)) return data.deviations
  if (Array.isArray(data.items)) return data.items
  return []
}

export function normalizeMaintenanceItems(
  data: MaintenancePlanResponse | undefined,
): MaintenancePlanItem[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  if (Array.isArray(data.items)) return data.items
  if (Array.isArray(data.maintenance_plan)) return data.maintenance_plan
  return []
}
