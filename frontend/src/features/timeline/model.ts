import type { LocalizedName } from "../blocks/types"
import { isoWeekNumber } from "../journal/display"
import type { OperationType } from "../journal/types"

export type TimelineSpan = "this" | "two"

export type TimelineApiBlock = {
  id: string
  name: string
}

export type TimelineApiCrop = {
  code: string
  names: LocalizedName
}

export type TimelineApiStage = {
  date: string
  code: string
  names: LocalizedName
}

export type TimelineApiHarvest = {
  date: string
  pass_no: number
  kg: string
}

export type TimelineApiOperation = {
  date: string
  type: OperationType
  products: string[]
}

export type TimelineApiIrrigationWeek = {
  week_start: string
  count: number
}

export type TimelineApiRow = {
  block: TimelineApiBlock
  crop: TimelineApiCrop | null
  season_start: string | null
  first_harvest_date: string | null
  stages: TimelineApiStage[]
  harvest: TimelineApiHarvest[]
  operations: TimelineApiOperation[]
  irrigation_weeks: TimelineApiIrrigationWeek[]
}

export type TimelineResponse = {
  date_from: string
  date_to: string
  blocks: TimelineApiRow[]
}

export type CropPalette = {
  solid: string
  light: string
  border: string
}

export type TimelineYearBar = {
  year: number
  startPct: number
  endPct: number
  splitPct: number | null
}

export type TimelineStageMarker = {
  id: string
  code: string
  name: LocalizedName
  date: string
  xPct: number
}

export type TimelineHarvestMarker = {
  id: string
  date: string
  passNo: number
  kg: string
  xPct: number
}

export type TimelineOpMarker = {
  id: string
  date: string
  products: string[]
  operationType: OperationType
  color: string
  xPct: number
}

export type TimelineIrrigationBin = {
  key: string
  year: number
  week: number
  count: number
  startPct: number
  widthPct: number
}

export type TimelineRowData = {
  block: TimelineApiBlock
  crop: TimelineApiCrop | null
  palette: CropPalette
  bars: TimelineYearBar[]
  stages: TimelineStageMarker[]
  harvests: TimelineHarvestMarker[]
  operations: TimelineOpMarker[]
  irrigations: TimelineIrrigationBin[]
}

const CROP_PALETTES: Record<string, CropPalette> = {
  table_grape: { solid: "#7C3AED", light: "#DDD6FE", border: "#6D28D9" },
  olive: { solid: "#2D6A4F", light: "#D8F3DC", border: "#1B4332" },
  apple: { solid: "#DC2626", light: "#FECACA", border: "#B91C1C" },
  pear: { solid: "#65A30D", light: "#ECFCCB", border: "#4D7C0F" },
  wheat: { solid: "#D97706", light: "#FEF3C7", border: "#B45309" },
  barley: { solid: "#B45309", light: "#FDE68A", border: "#92400E" },
  citrus: { solid: "#EA580C", light: "#FFEDD5", border: "#C2410C" },
}

const FALLBACK_PALETTES: CropPalette[] = [
  { solid: "#0D9488", light: "#CCFBF1", border: "#0F766E" },
  { solid: "#2563EB", light: "#DBEAFE", border: "#1D4ED8" },
  { solid: "#059669", light: "#D1FAE5", border: "#047857" },
  { solid: "#9333EA", light: "#F3E8FF", border: "#7E22CE" },
]

const DEFAULT_PALETTE: CropPalette = {
  solid: "#40916C",
  light: "#D8F3DC",
  border: "#2D6A4F",
}

export const OP_COLORS = {
  nutrition: "#2563EB",
  protection: "#DC2626",
  foliar: "#9333EA",
  canopy: "#D97706",
  other: "#4B5563",
} as const

export function cropPalette(cropCode: string | null | undefined): CropPalette {
  if (cropCode === null || cropCode === undefined || cropCode === "") {
    return DEFAULT_PALETTE
  }
  const direct = CROP_PALETTES[cropCode]
  if (direct !== undefined) return direct
  let hash = 0
  for (let i = 0; i < cropCode.length; i += 1) {
    hash = (hash * 31 + cropCode.charCodeAt(i)) >>> 0
  }
  return FALLBACK_PALETTES[hash % FALLBACK_PALETTES.length] ?? DEFAULT_PALETTE
}

export function operationColor(type: OperationType | null): string {
  if (type === "fertigation" || type === "nitrogen_application") {
    return OP_COLORS.nutrition
  }
  if (type === "crop_protection_spray" || type === "herbicide") {
    return OP_COLORS.protection
  }
  if (type === "foliar_application" || type === "growth_regulator") {
    return OP_COLORS.foliar
  }
  if (
    type === "pruning" ||
    type === "shoot_cluster_thinning" ||
    type === "leaf_removal" ||
    type === "girdling" ||
    type === "cover_netting"
  ) {
    return OP_COLORS.canopy
  }
  return OP_COLORS.other
}

export function monthLabels(lang: string): string[] {
  const formatter = new Intl.DateTimeFormat(`${lang}-u-nu-latn`, {
    month: "short",
    timeZone: "UTC",
  })
  return Array.from({ length: 12 }, (_, index) =>
    formatter.format(new Date(Date.UTC(2026, index, 15, 12))),
  )
}

function parseIsoParts(isoDate: string): [number, number, number] | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate)
  if (match === null) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  if (month < 1 || month > 12 || day < 1 || day > 31) return null
  return [year, month, day]
}

function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

function positionPct(
  isoDate: string,
  years: number[],
  dayOffset: number,
): number | null {
  const parts = parseIsoParts(isoDate)
  if (parts === null) return null
  const [year, month, day] = parts
  const yearIndex = years.indexOf(year)
  if (yearIndex === -1) return null
  const dim = daysInMonth(year, month)
  const frac = Math.min(1, Math.max(0, (day - 1 + dayOffset) / dim))
  const totalMonths = years.length * 12
  return ((yearIndex * 12 + (month - 1) + frac) / totalMonths) * 100
}

export function dateToAxisPct(isoDate: string, years: number[]): number | null {
  return positionPct(isoDate, years, 0.5)
}

export function dateStartPct(isoDate: string, years: number[]): number | null {
  return positionPct(isoDate, years, 0)
}

export function dateEndPct(isoDate: string, years: number[]): number | null {
  return positionPct(isoDate, years, 1)
}

function firstHarvestInYear(entries: TimelineApiHarvest[], year: number): string | null {
  const prefix = `${year}-`
  let earliest: string | null = null
  for (const entry of entries) {
    if (!entry.date.startsWith(prefix)) continue
    if (earliest === null || entry.date < earliest) earliest = entry.date
  }
  return earliest
}

export function buildYearBar(
  year: number,
  seasonStart: string | null,
  harvests: TimelineApiHarvest[],
  years: number[],
): TimelineYearBar | null {
  const effectiveStart =
    seasonStart !== null && seasonStart.startsWith(`${year}-`)
      ? seasonStart
      : `${year}-01-01`
  const startPct = dateStartPct(effectiveStart, years)
  const endPct = dateEndPct(`${year}-12-31`, years)
  if (startPct === null || endPct === null) return null

  const firstHarvest = firstHarvestInYear(harvests, year)
  let splitPct: number | null = null
  if (firstHarvest !== null) {
    if (firstHarvest <= effectiveStart) {
      splitPct = startPct
    } else {
      splitPct = dateStartPct(firstHarvest, years)
    }
  }
  return { year, startPct, endPct, splitPct }
}

export function buildStageMarkers(
  stages: TimelineApiStage[],
  years: number[],
): TimelineStageMarker[] {
  const seen = new Set<string>()
  const out: TimelineStageMarker[] = []
  for (const stage of stages) {
    const xPct = dateToAxisPct(stage.date, years)
    if (xPct === null) continue
    const id = `${stage.code}-${stage.date}`
    if (seen.has(id)) continue
    seen.add(id)
    out.push({
      id,
      code: stage.code,
      name: stage.names,
      date: stage.date,
      xPct,
    })
  }
  out.sort((a, b) => a.date.localeCompare(b.date))
  return out
}

export function buildHarvestMarkers(
  entries: TimelineApiHarvest[],
  years: number[],
): TimelineHarvestMarker[] {
  const out: TimelineHarvestMarker[] = []
  entries.forEach((entry, index) => {
    const xPct = dateToAxisPct(entry.date, years)
    if (xPct === null) return
    out.push({
      id: `${entry.date}-${entry.pass_no}-${index}`,
      date: entry.date,
      passNo: entry.pass_no,
      kg: entry.kg,
      xPct,
    })
  })
  out.sort((a, b) => a.date.localeCompare(b.date) || a.passNo - b.passNo)
  return out
}

export function buildOpMarkers(
  operations: TimelineApiOperation[],
  years: number[],
): TimelineOpMarker[] {
  const out: TimelineOpMarker[] = []
  operations.forEach((op, index) => {
    const xPct = dateToAxisPct(op.date, years)
    if (xPct === null) return
    out.push({
      id: `${op.date}-${op.type}-${index}`,
      date: op.date,
      products: op.products,
      operationType: op.type,
      color: operationColor(op.type),
      xPct,
    })
  })
  out.sort((a, b) => a.date.localeCompare(b.date))
  return out
}

function weekIsoBounds(weekStart: string): {
  startIso: string
  endIso: string
  isoYear: number
  isoWeek: number
} | null {
  const parts = parseIsoParts(weekStart)
  if (parts === null) return null
  const monday = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]))
  const thursday = new Date(monday)
  thursday.setUTCDate(monday.getUTCDate() + 3)
  const sunday = new Date(monday)
  sunday.setUTCDate(monday.getUTCDate() + 6)
  return {
    startIso: monday.toISOString().slice(0, 10),
    endIso: sunday.toISOString().slice(0, 10),
    isoYear: thursday.getUTCFullYear(),
    isoWeek: isoWeekNumber(weekStart),
  }
}

export function buildIrrigationBins(
  weeks: TimelineApiIrrigationWeek[],
  years: number[],
): TimelineIrrigationBin[] {
  if (years.length === 0) return []
  const axisStart = `${years[0]}-01-01`
  const axisEnd = `${years[years.length - 1]}-12-31`
  const bins: TimelineIrrigationBin[] = []
  for (const item of weeks) {
    if (item.count <= 0) continue
    const bounds = weekIsoBounds(item.week_start)
    if (bounds === null) continue
    if (bounds.endIso < axisStart || bounds.startIso > axisEnd) continue
    const clampedStart = bounds.startIso < axisStart ? axisStart : bounds.startIso
    const clampedEnd = bounds.endIso > axisEnd ? axisEnd : bounds.endIso
    const startPct = dateStartPct(clampedStart, years)
    const endPct = dateEndPct(clampedEnd, years)
    if (startPct === null || endPct === null) continue
    bins.push({
      key: item.week_start,
      year: bounds.isoYear,
      week: bounds.isoWeek,
      count: item.count,
      startPct,
      widthPct: Math.max(0.6, endPct - startPct),
    })
  }
  bins.sort((a, b) => a.startPct - b.startPct)
  return bins
}

export function mapTimelineRow(row: TimelineApiRow, years: number[]): TimelineRowData {
  const bars = years
    .map((year) => buildYearBar(year, row.season_start, row.harvest, years))
    .filter((bar): bar is TimelineYearBar => bar !== null)
  return {
    block: row.block,
    crop: row.crop,
    palette: cropPalette(row.crop?.code),
    bars,
    stages: buildStageMarkers(row.stages, years),
    harvests: buildHarvestMarkers(row.harvest, years),
    operations: buildOpMarkers(row.operations, years),
    irrigations: buildIrrigationBins(row.irrigation_weeks, years),
  }
}

export function irrigationOpacity(count: number): number {
  if (count >= 3) return 1
  if (count === 2) return 0.65
  return 0.35
}
