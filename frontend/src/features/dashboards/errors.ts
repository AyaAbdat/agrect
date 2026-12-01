import { ApiError } from "../../lib/api"

const DASHBOARD_ERRORS: Record<string, string> = {
  "dashboard.title_required": "dashboards.errors.titleRequired",
  "dashboard.title_too_long": "dashboards.errors.titleTooLong",
  "dashboard.series_count": "dashboards.errors.seriesCount",
  "dashboard.metric_unknown": "dashboards.errors.metricUnknown",
  "series.metric_unknown": "dashboards.errors.metricUnknown",
  "series.metric_unavailable": "dashboards.errors.metricUnavailable",
  "dashboard.block_required": "dashboards.errors.blockRequired",
  "series.block_required": "dashboards.errors.blockRequired",
  "block.not_found": "dashboards.errors.blockNotInFarm",
  "dashboard.range_dates_required": "dashboards.errors.datesRequired",
  "series.range_invalid": "dashboards.errors.rangeInvalid",
  "series.range_too_long": "dashboards.errors.rangeTooLong",
  "dashboard.chart_not_found": "dashboards.errors.notFound",
  "conflict.version": "dashboards.errors.conflict",
  "conflict.version_required": "dashboards.errors.conflict",
}

export function dashboardErrorKey(code: string): string {
  return DASHBOARD_ERRORS[code] ?? "dashboards.errors.save"
}

function normalizeFieldKey(field: string): string {
  if (field === "series.0.metric" || field === "series[0].metric") return "series0_metric"
  if (field === "series.0.block_id" || field === "series[0].block_id") return "series0_block"
  if (field === "series.1.metric" || field === "series[1].metric") return "series1_metric"
  if (field === "series.1.block_id" || field === "series[1].block_id") return "series1_block"
  if (field === "series") return "series"
  if (field === "range.from" || field === "from") return "from"
  if (field === "range.to" || field === "to") return "to"
  if (field === "range.preset" || field === "range") return "range"
  return field.split(".").pop() ?? field
}

export function dashboardErrorState(error: unknown): {
  form: string | null
  fields: Record<string, string>
} {
  if (!(error instanceof ApiError)) {
    return { form: "dashboards.errors.save", fields: {} }
  }
  if (error.status === 409 || error.status === 428) {
    return { form: "dashboards.errors.conflict", fields: {} }
  }
  const fields: Record<string, string> = {}
  for (const [field, code] of Object.entries(error.fields)) {
    fields[normalizeFieldKey(field)] = dashboardErrorKey(code)
  }
  if (Object.keys(fields).length > 0) return { form: null, fields }
  return { form: dashboardErrorKey(error.code), fields: {} }
}
