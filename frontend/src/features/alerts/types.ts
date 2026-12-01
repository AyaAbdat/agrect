export type AlertSeverity = "critical" | "warning" | "info"

export type AlertState = "open" | "acknowledged" | "resolved"

export type AlertItem = {
  id: string
  farm_id: string
  block_id: string | null
  kind: string
  severity: AlertSeverity
  state: AlertState
  dedupe_key: string
  message_code: string
  params: Record<string, string | null | undefined>
  first_seen: string
  last_seen: string
  acknowledged_at: string | null
  acknowledged_by: string | null
  resolved_at: string | null
  version: number
  source: "calculated"
}

export type AlertList = {
  alerts: AlertItem[]
}

export type AlertCount = {
  critical: number
  warning: number
  info: number
  total: number
}

export type AlertSettings = {
  frost_threshold_c: string | null
  frost_threshold_effective_c: string
  frost_threshold_source: "definition" | "entered"
  heat_threshold_c: string | null
  weather_stale_hours: number
  version: number
}

export const SEVERITY_ORDER: readonly AlertSeverity[] = ["critical", "warning", "info"]
