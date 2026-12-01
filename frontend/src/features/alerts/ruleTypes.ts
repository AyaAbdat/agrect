export type AlertRuleCondition = "above" | "below" | "between" | "reaches"

export type AlertRuleHorizon = "now" | "6" | "12" | "24" | "48" | "72"

export type AlertRuleBlocksMode = "all" | "chosen"

export type AlertRuleRepeat = "once_per_event" | "hourly_while_active"

export type AlertRuleParameter = {
  code: string
  unit: string | null
  scope: string
  horizons: string[]
  available: boolean
}

export type AlertRuleTemplate = {
  code: string
  parameter: string
  condition: AlertRuleCondition
  horizon: string
  available?: boolean
}

export type AlertRule = {
  id: string
  name: string
  parameter: string
  unit?: string | null
  condition: AlertRuleCondition
  threshold: string | number
  threshold_high: string | number | null
  lasting_h: number | null
  horizon: string
  blocks: AlertRuleBlocksMode
  block_ids: string[]
  notify_user_ids: string[]
  channels: string[]
  repeat: AlertRuleRepeat
  enabled: boolean
  version: number
}

export type FiredRuleAlert = {
  id: string
  rule_id?: string | null
  rule_name?: string | null
  block_id: string | null
  kind: string
  severity?: string
  state?: string
  message_code?: string
  params?: Record<string, string | number | null | undefined>
  value?: string | number | null
  threshold?: string | number | null
  unit?: string | null
  parameter?: string | null
  first_seen?: string
  last_seen?: string
  fired_at?: string
}

export type ParametersResponse =
  | AlertRuleParameter[]
  | { parameters: AlertRuleParameter[] }

export type TemplatesResponse =
  | AlertRuleTemplate[]
  | { templates: AlertRuleTemplate[] }

export type RulesResponse =
  | AlertRule[]
  | { rules: AlertRule[] }
  | { items: AlertRule[] }

export type FiredResponse =
  | FiredRuleAlert[]
  | { alerts: FiredRuleAlert[] }
  | { items: FiredRuleAlert[] }

export const RULE_CONDITIONS: AlertRuleCondition[] = [
  "above",
  "below",
  "between",
  "reaches",
]

export const ALL_HORIZONS: AlertRuleHorizon[] = [
  "now",
  "6",
  "12",
  "24",
  "48",
  "72",
]

export const RULE_REPEATS: AlertRuleRepeat[] = [
  "once_per_event",
  "hourly_while_active",
]

export function normalizeHorizon(raw: string | number | null | undefined): string {
  if (raw === null || raw === undefined) return "now"
  const text = String(raw).trim()
  if (text === "0" || text === "now") return "now"
  return text.replace(/h$/i, "")
}

export function formatRuleUnit(unit: string | null | undefined): string {
  if (unit === null || unit === undefined || unit === "") return ""
  switch (unit) {
    case "degc":
      return "°C"
    case "h":
      return "h"
    case "kpa":
      return "kPa"
    case "m_s":
      return "m/s"
    case "mm":
      return "mm"
    case "degc_day":
      return "°C·d"
    case "portions":
      return "CP"
    default:
      return unit
  }
}

export function extractParameters(data: ParametersResponse | undefined): AlertRuleParameter[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  return Array.isArray(data.parameters) ? data.parameters : []
}

export function extractTemplates(data: TemplatesResponse | undefined): AlertRuleTemplate[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  return Array.isArray(data.templates) ? data.templates : []
}

export function extractRules(data: RulesResponse | undefined): AlertRule[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  if ("rules" in data && Array.isArray(data.rules)) return data.rules
  if ("items" in data && Array.isArray(data.items)) return data.items
  return []
}

export function extractFired(data: FiredResponse | undefined): FiredRuleAlert[] {
  if (data === undefined) return []
  if (Array.isArray(data)) return data
  if ("alerts" in data && Array.isArray(data.alerts)) return data.alerts
  if ("items" in data && Array.isArray(data.items)) return data.items
  return []
}
