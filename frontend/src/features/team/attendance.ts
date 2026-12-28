import { ApiError } from "../../lib/api"

export type AttendanceStatus = "present" | "absent" | "half_day" | "leave"
export const ATTENDANCE_STATUSES: AttendanceStatus[] = ["present", "half_day", "leave", "absent"]

/** Local times as HH:MM; null = the farm has not set it. */
export type WorkdayTimes = {
  workday_start: string | null
  workday_end: string | null
  late_after: string | null
}

export type Workday = WorkdayTimes & { version: number }

export type AttendanceItem = {
  worker_id: string
  worker_name: string
  date: string
  status: AttendanceStatus
  arrival_time: string | null
  departure_time: string | null
  hours: string | null
  source: "entered" | "calculated"
  late: boolean | null
  left_early: boolean | null
  note: string | null
}

export type AttendancePerson = {
  worker_id: string
  worker_name: string
  role: string
  has_app: boolean
}

export type AttendanceSheet = {
  date: string
  items: AttendanceItem[]
  people: AttendancePerson[]
  workday: WorkdayTimes
  filled_by_name: string | null
  filled_at: string | null
  edited_by_name: string | null
  edited_at: string | null
  version: number | null
}

export type AttendanceTotals = {
  worker_id: string
  worker_name: string
  days_present: number
  half_days: number
  leave_days: number
  absent_days: number
  late_days: number
  early_days: number
  hours: string
  days_without_hours: number
  labour_dzd: string | null
  days_without_wage: number
}

export type AttendanceSummary = {
  date_from: string
  date_to: string
  labour_counted: boolean
  workers: AttendanceTotals[]
}

export type PersonAttendance = {
  month: string
  labour_counted: boolean
  totals: AttendanceTotals
  days: AttendanceItem[]
}

/** Everything read from attendance shares this start, so one save refreshes all of it. */
export const attendanceKey = (farmId: string | null) => ["attendance", farmId] as const
export const workdayKey = (farmId: string | null) => ["workday", farmId] as const

const ERRORS: Record<string, string> = {
  "attendance.departure_before_arrival": "team.attendance.errors.departure",
  "attendance.date_in_future": "team.attendance.errors.future",
  "attendance.items_required": "team.attendance.errors.nobody",
  "workday.end_before_start": "workday.errors.end",
  "workday.late_outside_workday": "workday.errors.late",
  "conflict.version": "team.errors.conflict",
  "conflict.version_required": "team.errors.conflict",
}

export function isConflict(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 409 || error.status === 428)
}

/** One message per field (the API's own field names), or one for the whole form. */
export function attendanceErrors(error: unknown): {
  form: string | null
  fields: Record<string, string>
} {
  if (!(error instanceof ApiError)) return { form: "team.errors.save", fields: {} }
  const fields = Object.fromEntries(
    Object.entries(error.fields).map(([field, code]) => [field, ERRORS[code] ?? "team.errors.save"]),
  )
  if (Object.keys(fields).length > 0) return { form: null, fields }
  if (error.status === 403) return { form: "team.attendance.errors.forbidden", fields: {} }
  return { form: ERRORS[error.code] ?? "team.errors.save", fields: {} }
}

/** "2026-03" moved by some months. */
export function shiftMonth(month: string, by: number): string {
  const moved = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1 + by, 1))
  return moved.toISOString().slice(0, 7)
}

export function formatMonth(month: string, lang: string): string {
  return new Intl.DateTimeFormat(`${lang}-u-nu-latn`, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T12:00:00Z`))
}
