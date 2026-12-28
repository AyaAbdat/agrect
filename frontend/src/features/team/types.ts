import type { OperationType } from "../journal/types"

export type WorkerRole =
  | "farm_manager"
  | "agronomist"
  | "irrigation_lead"
  | "scout"
  | "operator"
  | "owner"
  | "other"
  | "irrigation_technician"
  | "pivot_operator"
  | "electrical_technician"
  | "mechanic"
  | "worker"

export type WorkerKind = "permanent" | "seasonal"

export const WORKER_ROLES: WorkerRole[] = [
  "farm_manager",
  "agronomist",
  "irrigation_technician",
  "pivot_operator",
  "electrical_technician",
  "mechanic",
  "scout",
  "worker",
  "other",
]

export const WORKER_KINDS: WorkerKind[] = ["permanent", "seasonal"]

export type Worker = {
  id: string
  farm_id: string
  name: string
  role: WorkerRole
  kind: WorkerKind
  phone: string | null
  active: boolean
  version: number
  created_at: string
  updated_at: string
  status?: "no_app" | "invited" | "active" | "removed"
  email?: string | null
  first_name?: string | null
  last_name?: string | null
  has_photo?: boolean
  invite_expires_at?: string | null
  access?: {
    parts: string[]
    all_blocks: boolean
    block_ids: string[]
    can_add: boolean
    actions: string[]
    money: string[]
  }
}

export type DoneBy = {
  worker_id: string | null
  name: string | null
  entered_by_name: string | null
  differs: boolean
}

export type InviteResult = {
  person: Worker
  email_sent: boolean
  invite_url: string
  expires_at: string
}

export type WorkerList = {
  workers: Worker[]
}

export type AttendanceItem = {
  worker_id: string
  worker_name: string
  present: boolean
  hours: string | null
  note: string | null
  source: "entered"
}

export type AttendanceDay = {
  date: string
  items: AttendanceItem[]
}

export type AttendanceSummaryRow = {
  worker_id: string
  worker_name: string
  days_present: number
  hours: string
  source: "calculated"
}

export type AttendanceSummary = {
  date_from: string
  date_to: string
  workers: AttendanceSummaryRow[]
}

export type NormCrop = {
  id: string
  code: string
  name: { fr: string; ar: string; en: string }
}

export type LabourNorm = {
  operation_type: OperationType
  crop: NormCrop | null
  total_hours: string
  total_area_ha: string
  h_per_ha: string | null
  operations_count: number
  source: "calculated"
}

export type LabourNormList = {
  season: number
  rows: LabourNorm[]
}

export type MachineType = "tractor" | "sprayer" | "combine" | "other"
export type MachineStatus = "ok" | "repair"

export const MACHINE_TYPES: MachineType[] = ["tractor", "sprayer", "combine", "other"]
export const MACHINE_STATUSES: MachineStatus[] = ["ok", "repair"]

/** powered: has an engine and an hour meter; implement: pulled, neither (D-129). */
export type MachineCategory = "powered" | "implement"
export type FuelType = "diesel" | "petrol" | "gas" | "electric"
export const MACHINE_CATEGORIES: MachineCategory[] = ["powered", "implement"]
export const FUEL_TYPES: FuelType[] = ["diesel", "petrol", "gas", "electric"]

export type Machine = {
  id: string
  farm_id: string
  type: MachineType
  name: string
  category: MachineCategory
  fuel_type: FuelType | null
  assigned_block_id: string | null
  working_width_m: string | null
  wear_parts: string | null
  next_service_h: string | null
  purchase_dzd: string | null
  purchase_date: string | null
  money_hidden?: boolean
  status: MachineStatus
  engine_hours_reading: string | null
  reading_date: string | null
  version: number
  created_at: string
  updated_at: string
}

export type MachineListItem = Machine & {
  current_engine_hours: string | null
  current_engine_hours_source: "calculated" | null
  next_service_due: boolean | null
  maintenance: MaintenanceItem[]
}

export type MachineList = {
  machines: MachineListItem[]
}

export type MachineBrief = {
  id: string
  name: string
}

export type MaintenanceDue = {
  due_by_hours: boolean
  due_by_date: boolean
  next_due_h: string | null
  next_due_date: string | null
  overdue: boolean
  source: "calculated"
}

export type MaintenanceItem = {
  id: string
  farm_id: string
  machine: MachineBrief
  task: string
  interval_h: string | null
  interval_days: number | null
  last_done_date: string | null
  last_done_h: string | null
  due: MaintenanceDue
  version: number
  created_at: string
  updated_at: string
}

export type MaintenanceList = {
  items: MaintenanceItem[]
}

export type MachineSeasonUse = {
  season: number
  uses_count: number
  jobs_count: number
  job_hours: string
  hours: string
  fuel_l: string
  area_ha: string
  avg_work_rate_ha_h: string | null
  source: "calculated"
}

export type MachineDetail = MachineListItem & {
  uses_this_season: MachineSeasonUse
}

export type QualificationKind =
  | "spray_applicator"
  | "first_aid"
  | "hygiene"
  | "health_safety"
  | "other"

export type Qualification = {
  id: string
  worker_id: string
  kind: QualificationKind
  title: string | null
  obtained_on: string
  expires_on: string | null
  valid_today: boolean
  expiring_60d: boolean
  has_file: boolean
  mime: string | null
  version: number
}

export type PersonRow = {
  worker: Worker
  login: boolean
  qualifications: number
  expiring_60d: number
  spray_trained: boolean
}

export type PeopleList = {
  summary: {
    people: number
    with_login: number
    trained_spray_applicators: number
    expiring_60d: number
  }
  people: PersonRow[]
}

export type PersonDetail = {
  worker: Worker
  login: boolean
  qualifications: Qualification[]
  records: { operation_id: string; date: string; type: string; block_id: string; block_name: string; role: string }[]
}
