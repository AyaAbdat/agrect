import { formatNumber } from "../../lib/format"
import {
  UNIT_HOURS,
  UNIT_MM,
  UNIT_RAD_SUM_J_CM2,
  UNIT_RADIATION_W_M2,
  UNIT_RH_PERCENT,
  UNIT_TEMP_C,
  UNIT_VPD_KPA,
  UNIT_WIND_M_S,
} from "../../lib/units"
import {
  asNumber,
  formatAxisDate,
  formatMediumDate,
  shiftIsoDate,
} from "../weather/format"
import type {
  ChartRangeSpec,
  MetricOption,
  SeriesPoint,
  SeriesSource,
} from "./types"
import { seasonBounds, seasonOf } from "../seasons/seasons"

type TranslateFn = (key: string, opts?: Record<string, unknown>) => string

export type ChartDatum = {
  date: string
  label: string
  v0: number | null
  s0: SeriesSource | null
  v1: number | null
  s1: SeriesSource | null
}

const MAX_ENUMERATED_DAYS = 731

export function metricLabel(code: string, t: TranslateFn): string {
  return t(`dashboards.metrics.${code}`, { defaultValue: code })
}

export function groupLabel(group: string, t: TranslateFn): string {
  return t(`dashboards.groups.${group}`, { defaultValue: group })
}

export function unitLabel(unit: string | null | undefined, t: TranslateFn): string {
  if (unit === null || unit === undefined || unit === "") return ""
  switch (unit) {
    case "mm":
      return UNIT_MM
    case "degc":
    case "c":
    case "°C":
      return UNIT_TEMP_C
    case "degc_day":
    case "c_day":
      return t("weather.unitCday")
    case "pct":
    case "%":
      return UNIT_RH_PERCENT
    case "pct_taw":
      return t("dashboards.units.pctTaw")
    case "m_s":
    case "m/s":
      return UNIT_WIND_M_S
    case "kpa":
    case "kPa":
      return UNIT_VPD_KPA
    case "w_m2":
    case "W/m2":
      return UNIT_RADIATION_W_M2
    case "j_cm2":
    case "J/cm2":
      return UNIT_RAD_SUM_J_CM2
    case "h":
    case "hours":
      return UNIT_HOURS
    case "kg":
      return t("dashboards.units.kg")
    case "kg_ha":
    case "kg/ha":
      return t("dashboards.units.kgHa")
    case "m3":
    case "m³":
      return t("dashboards.units.m3")
    case "m3_ha":
    case "m³/ha":
      return t("dashboards.units.m3Ha")
    case "l":
      return t("dashboards.units.l")
    case "dzd":
    case "DZD":
      return t("dashboards.units.dzd")
    case "days":
      return t("dashboards.units.days")
    case "portions":
      return t("dashboards.units.portions")
    case "count":
      return t("dashboards.units.count")
    default:
      return unit
  }
}

export function isBarMetric(metricCode: string): boolean {
  const code = metricCode.toLowerCase()
  return (
    code === "rain" ||
    code.startsWith("rain_") ||
    code === "applied_mm" ||
    code === "irrigation" ||
    code.startsWith("irrigation_") ||
    code === "water_applied" ||
    code.startsWith("water_applied_") ||
    code === "kg" ||
    code === "harvest" ||
    code.startsWith("harvest_") ||
    code === "yield" ||
    code.startsWith("yield_")
  )
}

export function groupMetrics(
  metrics: MetricOption[],
): { group: string; items: MetricOption[] }[] {
  const map = new Map<string, MetricOption[]>()
  for (const metric of metrics) {
    const bucket = map.get(metric.group)
    if (bucket === undefined) {
      map.set(metric.group, [metric])
    } else {
      bucket.push(metric)
    }
  }
  return [...map.entries()].map(([group, items]) => ({ group, items }))
}

export function resolveChartRange(
  range: ChartRangeSpec,
  todayIso: string,
): { from: string; to: string } {
  if (range.preset === "custom") {
    return {
      from: range.from ?? shiftIsoDate(todayIso, -29),
      to: range.to ?? todayIso,
    }
  }
  if (range.from !== null && range.from !== "" && range.to !== null && range.to !== "") {
    return { from: range.from, to: range.to }
  }
  if (range.preset === "last_7d") {
    return { from: shiftIsoDate(todayIso, -6), to: todayIso }
  }
  if (range.preset === "last_30d") {
    return { from: shiftIsoDate(todayIso, -29), to: todayIso }
  }
  // Season: from the start of this farm season (September, D-142) to today.
  return { from: seasonBounds(seasonOf(todayIso)).from, to: todayIso }
}

export function formatRangeSubtitle(
  range: ChartRangeSpec,
  resolved: { from: string; to: string },
  lang: string,
  t: TranslateFn,
): string {
  const span = `${formatMediumDate(resolved.from, lang)} – ${formatMediumDate(resolved.to, lang)}`
  if (range.preset === "custom") return span
  return `${t(`dashboards.ranges.${range.preset}`)} · ${span}`
}

function enumerateDates(from: string, to: string): string[] {
  if (from > to) return []
  const out: string[] = []
  let cursor = from
  for (let step = 0; step <= MAX_ENUMERATED_DAYS; step += 1) {
    out.push(cursor)
    if (cursor >= to) break
    cursor = shiftIsoDate(cursor, 1)
  }
  return out
}

export function buildChartRows(
  from: string,
  to: string,
  points0: SeriesPoint[],
  points1: SeriesPoint[],
  lang: string,
): ChartDatum[] {
  const map0 = new Map<string, SeriesPoint>()
  for (const pt of points0) {
    map0.set(pt.date, pt)
  }
  const map1 = new Map<string, SeriesPoint>()
  for (const pt of points1) {
    map1.set(pt.date, pt)
  }

  let dates = enumerateDates(from, to)
  if (dates.length === 0 || (dates.length > MAX_ENUMERATED_DAYS && dates[dates.length - 1] !== to)) {
    const union = new Set<string>([...map0.keys(), ...map1.keys()])
    dates = [...union].sort()
  }

  return dates.map((isoDate) => {
    const p0 = map0.get(isoDate)
    const p1 = map1.get(isoDate)
    const v0 = p0 === undefined ? null : asNumber(p0.value)
    const v1 = p1 === undefined ? null : asNumber(p1.value)
    return {
      date: isoDate,
      label: formatAxisDate(isoDate, lang),
      v0,
      s0: v0 === null ? null : (p0?.source ?? null),
      v1,
      s1: v1 === null ? null : (p1?.source ?? null),
    }
  })
}

export function hasIsolatedPoint(values: (number | null)[]): boolean {
  for (let idx = 0; idx < values.length; idx += 1) {
    if (values[idx] === null) continue
    const prev = idx > 0 ? values[idx - 1] : null
    const next = idx + 1 < values.length ? values[idx + 1] : null
    if (prev === null && next === null) return true
  }
  return false
}

export function formatSeriesValue(
  value: number | null,
  unit: string | null | undefined,
  lang: string,
  t: TranslateFn,
): string {
  if (value === null) return "—"
  const decimals = Number.isInteger(value) ? 0 : 1
  const formatted = formatNumber(value, decimals, lang)
  const unitText = unitLabel(unit, t)
  return unitText === "" ? formatted : `${formatted} ${unitText}`
}
