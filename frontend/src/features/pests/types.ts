export type TrapKind = "pheromone" | "sticky" | "light" | "camera" | "other"
export type TrapStatus = "no_threshold" | "no_count" | "below" | "above"

export type Trap = {
  id: string
  block_id: string
  name: string
  pest: string
  kind: TrapKind
  threshold: string | null
  lat: string | null
  lon: string | null
  lure_replaced_on: string | null
  notes: string | null
  active: boolean
  version: number
  latest_count: number | null
  latest_on: string | null
  count_today: number | null
  trend_pct: string | null
  days_above: number | null
  status: TrapStatus
}

export type TrapList = {
  today: string
  traps: Trap[]
  pressure: { pest: string; traps: number; traps_above: number; traps_counted: number; latest_total: number }[]
}

export type TrapDetail = {
  today: string
  trap: Trap
  days: { day: string; count: number | null }[]
  counts: { id: string; observed_on: string; count: number; notes: string | null }[]
}

export const KINDS: TrapKind[] = ["pheromone", "sticky", "light", "camera", "other"]

export const STATUS_COLOR: Record<TrapStatus, string> = {
  above: "#DC2626",
  below: "#16A34A",
  no_count: "#9CA3AF",
  no_threshold: "#9CA3AF",
}

export const STATUS_PILL: Record<TrapStatus, string> = {
  above: "bg-[#FEE2E2] text-[#991B1B]",
  below: "bg-[#DCFCE7] text-[#166534]",
  no_count: "bg-[#F3F4F6] text-mut",
  no_threshold: "bg-[#F3F4F6] text-mut",
}
