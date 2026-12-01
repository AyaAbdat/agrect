import { formatNumber } from "../../lib/format"
import { runClock } from "../soilwater/display"
import { asNumber } from "../weather/format"
import type {
  JournalItem,
  JournalTypeFilter,
  OperationLabour,
  OperationMachine,
  OperationType,
  OperationWarning,
  ProductUnit,
  RateBasis,
  SourceKind,
} from "./types"

const TYPE_KEYS: Record<OperationType, string> = {
  fertigation: "journal.types.fertigation",
  foliar_application: "journal.types.foliar",
  crop_protection_spray: "journal.types.treatment",
  herbicide: "journal.types.weed",
  pruning: "journal.types.pruning",
  shoot_cluster_thinning: "journal.types.thinning",
  growth_regulator: "journal.types.growthRegulator",
  girdling: "journal.types.girdling",
  leaf_removal: "journal.types.leafRemoval",
  cover_netting: "journal.types.coverNetting",
  tillage: "journal.types.tillage",
  sowing: "journal.types.sowing",
  nitrogen_application: "journal.types.nitrogen",
  other: "journal.types.other",
}

const FILTER_QUERY: Record<Exclude<JournalTypeFilter, "all" | "more" | "waiting_review">, string> = {
  fertigation: "fertigation",
  treatment: "crop_protection_spray",
  foliar: "foliar_application",
  irrigation: "irrigation",
  weed: "herbicide",
  pruning: "pruning",
  thinning: "shoot_cluster_thinning",
  harvest: "harvest",
  stages: "stage",
  scouting: "scouting",
}

const MORE_TYPES: OperationType[] = [
  "growth_regulator",
  "girdling",
  "leaf_removal",
  "cover_netting",
  "tillage",
  "sowing",
  "nitrogen_application",
  "other",
]

export function operationTypeKey(type: OperationType): string {
  return TYPE_KEYS[type]
}

export function journalTypesQuery(filter: JournalTypeFilter): string | null {
  if (filter === "all" || filter === "waiting_review") return null
  if (filter === "more") return MORE_TYPES.join(",")
  return FILTER_QUERY[filter]
}

export function isoWeekNumber(isoDate: string): number {
  const [year, month, day] = isoDate.split("-").map(Number)
  const utc = new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, day ?? 1))
  const dayNum = utc.getUTCDay() || 7
  utc.setUTCDate(utc.getUTCDate() + 4 - dayNum)
  const yearStart = new Date(Date.UTC(utc.getUTCFullYear(), 0, 1))
  return Math.ceil(((utc.getTime() - yearStart.getTime()) / 86400000 + 1) / 7)
}

export function isoWeekText(isoDate: string, lang: string): string {
  return formatNumber(isoWeekNumber(isoDate), 0, lang)
}

export function itemTypeKey(item: JournalItem): string {
  if (item.kind === "irrigation") return "journal.kind.irrigation"
  if (item.kind === "harvest") return "journal.kind.harvest"
  if (item.kind === "stage") return "journal.kind.stage"
  if (item.kind === "capture") return "journal.kind.capture"
  if (item.operation_type !== null) return operationTypeKey(item.operation_type)
  return "journal.kind.operation"
}

const CAPTURE_TITLE_KEYS: Record<string, { base: string; withCaption: string }> = {
  "capture.title.photo": {
    base: "captures.titles.photo",
    withCaption: "captures.titles.photoWithCaption",
  },
  "capture.title.voice": {
    base: "captures.titles.voice",
    withCaption: "captures.titles.voiceWithCaption",
  },
  "capture.title.text": {
    base: "captures.titles.text",
    withCaption: "captures.titles.textWithCaption",
  },
}

const PRODUCT_UNITS = new Set<ProductUnit>(["kg", "g", "l", "ml", "unit"])
const RATE_BASES = new Set<RateBasis>(["per_ha", "per_100l", "per_block"])

function isOperationType(value: string): value is OperationType {
  return Object.prototype.hasOwnProperty.call(TYPE_KEYS, value)
}

function isProductUnit(value: string): value is ProductUnit {
  return PRODUCT_UNITS.has(value as ProductUnit)
}

function isRateBasis(value: string): value is RateBasis {
  return RATE_BASES.has(value as RateBasis)
}

function nonEmpty(value: string | null | undefined): string | null {
  if (typeof value !== "string") return null
  const trimmed = value.trim()
  return trimmed === "" ? null : trimmed
}

function formatCanonical(value: string | null | undefined, lang: string, maxDecimals = 2): string {
  const parsed = asNumber(value)
  if (parsed === null) return "—"
  const decimals = Number.isInteger(parsed) ? 0 : maxDecimals
  return formatNumber(parsed, decimals, lang)
}

export function captureTitleText(
  item: JournalItem,
  t: (key: string, opts?: Record<string, string>) => string,
): string {
  const code = item.title_code
  if (code !== null && code !== undefined && code !== "") {
    const entry = CAPTURE_TITLE_KEYS[code]
    const rawParams = item.title_params ?? item.params
    const caption = nonEmpty(rawParams?.caption ?? item.caption)
    if (entry !== undefined) {
      return caption !== null ? t(entry.withCaption, { caption }) : t(entry.base)
    }
  }
  return nonEmpty(item.title) ?? t(itemTypeKey(item))
}

export function journalTitleText(
  item: JournalItem,
  lang: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string {
  const code = nonEmpty(item.title_code)
  const params = item.title_params ?? item.params ?? {}

  if (code !== null) {
    if (code in CAPTURE_TITLE_KEYS) {
      return captureTitleText(item, t)
    }

    if (code === "journal.title.operation") {
      const rawType = nonEmpty(params.operation_type)
      const typeLabel =
        rawType !== null && isOperationType(rawType)
          ? t(operationTypeKey(rawType))
          : t(itemTypeKey(item))
      const target = nonEmpty(params.target)
      return target !== null
        ? t("journal.titles.operationTarget", { type: typeLabel, target })
        : typeLabel
    }

    if (code === "journal.title.operation_product") {
      const product = nonEmpty(params.product)
      const rateRaw = nonEmpty(params.rate)
      const unitRaw = nonEmpty(params.rate_unit)
      const basisRaw = nonEmpty(params.rate_basis)
      if (product !== null && rateRaw !== null && unitRaw !== null) {
        const rate = formatCanonical(rateRaw, lang)
        const unit = isProductUnit(unitRaw) ? unitLabel(unitRaw, t) : unitRaw
        if (basisRaw !== null && isRateBasis(basisRaw)) {
          return t("journal.titles.operationProduct", {
            product,
            rate,
            unit,
            basis: t(`journal.rateBasis.${basisRaw}`),
          })
        }
        return t("journal.titles.operationProductSimple", { product, rate, unit })
      }
      if (product !== null) return product
      const rawType = nonEmpty(params.operation_type)
      return rawType !== null && isOperationType(rawType)
        ? t(operationTypeKey(rawType))
        : t(itemTypeKey(item))
    }

    if (code === "journal.title.irrigation") {
      const depth = formatCanonical(params.depth_mm, lang, 1)
      const volume = formatCanonical(params.volume_m3, lang, 1)
      const durationNum = asNumber(params.duration_min)
      const duration = durationNum !== null ? runClock(durationNum, lang) : "—"
      return t("journal.titles.irrigation", { depth, volume, duration })
    }

    if (code === "journal.title.harvest") {
      const pass = formatNumber(asNumber(params.pass_no), 0, lang)
      const kg = formatCanonical(params.kg, lang, 0)
      const kgHa = formatCanonical(params.kg_ha, lang, 0)
      return t("journal.titles.harvest", { pass, kg, kgHa })
    }

    if (code === "journal.title.stage") {
      const stageName =
        nonEmpty(lang === "ar" ? params.stage_name_ar : lang === "en" ? params.stage_name_en : params.stage_name_fr) ??
        nonEmpty(params.stage_name_fr) ??
        nonEmpty(params.stage_name_en) ??
        nonEmpty(params.stage_name_ar)
      const stageCode = nonEmpty(params.stage_code)
      if (stageName !== null && stageCode !== null && stageName !== stageCode) {
        return t("journal.titles.stageWithCode", { name: stageName, code: stageCode })
      }
      if (stageName !== null) return stageName
      if (stageCode !== null) return stageCode
      return t("journal.kind.stage")
    }

    if (code === "journal.title.soil_check") {
      const feel = nonEmpty(params.feel)
      return feel !== null
        ? t("journal.titles.soilCheckFeel", { feel })
        : t("journal.titles.soilCheck")
    }
  }

  return nonEmpty(item.title) ?? t(itemTypeKey(item))
}

export function journalDetailsText(
  item: JournalItem,
  lang: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string | null {
  const existing = nonEmpty(item.details)
  if (existing !== null) return existing

  const code = nonEmpty(item.title_code)
  const params = item.title_params ?? item.params
  if (code === null || params === null || params === undefined) return null

  if (code === "journal.title.operation" || code === "journal.title.operation_product") {
    const parts: string[] = []
    if (code === "journal.title.operation_product") {
      const totalQty = nonEmpty(params.total_qty)
      const totalUnit = nonEmpty(params.total_unit)
      const areaHa = nonEmpty(params.area_ha)
      if (totalQty !== null && totalUnit !== null && isProductUnit(totalUnit) && areaHa !== null) {
        const total = totalOnAreaText(totalQty, totalUnit, areaHa, lang, t)
        if (total !== "—") parts.push(total)
      }
      const target = nonEmpty(params.target)
      if (target !== null) parts.push(`${t("journal.target")}: ${target}`)
    }
    const waterM3 = nonEmpty(params.water_m3_ha)
    if (waterM3 !== null) {
      parts.push(t("journal.print.waterM3Ha", { m3: formatCanonical(waterM3, lang) }))
    }
    const valves = nonEmpty(params.valves)
    if (valves !== null) parts.push(`${t("journal.valves")}: ${valves}`)
    return parts.length > 0 ? parts.join(" · ") : null
  }

  return null
}

export function sourceKey(kind: SourceKind): string {
  if (kind === "measured") return "journal.source.measured"
  if (kind === "entered") return "journal.source.entered"
  if (kind === "estimated") return "weather.estimated"
  return "weather.calculated"
}

export function sourceBadgeClass(kind: SourceKind): string {
  if (kind === "estimated") return "bg-[#E5E7EB] text-mut"
  if (kind === "entered") return "bg-mint text-pri"
  if (kind === "measured") return "bg-[#DBEAFE] text-[#1D4ED8]"
  return "bg-mint text-pri"
}

export function unitLabel(unit: ProductUnit, t: (key: string) => string): string {
  return t(`journal.units.${unit}`)
}

export function scaleQty(
  value: string,
  unit: ProductUnit,
): { qty: number; unit: ProductUnit } | null {
  const parsed = asNumber(value)
  if (parsed === null) return null
  if (unit === "ml" && parsed !== 0 && parsed % 1000 === 0) {
    return { qty: parsed / 1000, unit: "l" }
  }
  if (unit === "g" && parsed !== 0 && parsed % 1000 === 0) {
    return { qty: parsed / 1000, unit: "kg" }
  }
  return { qty: parsed, unit }
}

export function totalOnAreaText(
  totalQty: string,
  totalUnit: ProductUnit | null,
  areaHa: string,
  lang: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string {
  if (totalUnit === null) return "—"
  const scaled = scaleQty(totalQty, totalUnit)
  if (scaled === null) return "—"
  const qty = formatNumber(scaled.qty, scaled.unit === "l" || scaled.unit === "kg" ? 2 : 0, lang)
  const area = formatNumber(asNumber(areaHa), 2, lang)
  return t("journal.totalOnArea", {
    qty,
    unit: unitLabel(scaled.unit, t),
    area,
  })
}

export function groupByOperationType(items: JournalItem[]): { key: string; items: JournalItem[] }[] {
  const buckets = new Map<string, JournalItem[]>()
  for (const item of items) {
    const key =
      item.kind === "operation" && item.operation_type !== null ? item.operation_type : item.kind
    const list = buckets.get(key) ?? []
    list.push(item)
    buckets.set(key, list)
  }
  return [...buckets.entries()].map(([key, rows]) => ({ key, items: rows }))
}

export function waterLitersFromM3(m3Text: string): string | null {
  const trimmed = m3Text.trim().replace(",", ".")
  if (trimmed === "" || !/^-?\d+(\.\d+)?$/.test(trimmed)) return null
  const m3 = Number(trimmed)
  if (!Number.isFinite(m3) || m3 <= 0) return null
  return String(m3 * 1000)
}

export function m3FromWaterLiters(lHa: string | null | undefined): string {
  if (lHa === null || lHa === undefined || lHa === "") return ""
  const parsed = asNumber(lHa)
  if (parsed === null) return ""
  return String(parsed / 1000)
}

export function warningKey(warning: OperationWarning, index: number): string {
  if (warning.code === "labour.worker_inactive") {
    return `${warning.code}-${warning.worker ?? warning.worker_name ?? warning.product ?? index}`
  }
  if (warning.code === "equipment.machine_in_repair") {
    return `${warning.code}-${warning.machine ?? index}`
  }
  return `${warning.code}-${warning.product}`
}

export function warningText(
  warning: OperationWarning,
  t: (key: string, opts?: Record<string, string>) => string,
): string {
  if (warning.code === "labour.worker_inactive") {
    const worker = warning.worker ?? warning.worker_name ?? warning.product ?? ""
    return worker !== ""
      ? t("journal.workerInactive", { worker })
      : t("journal.workerInactiveGeneric")
  }
  if (warning.code === "equipment.machine_in_repair") {
    const machine = warning.machine ?? ""
    return machine !== ""
      ? t("journal.machineInRepair", { machine })
      : t("journal.machineInRepairGeneric")
  }
  return t("journal.unitMismatch", { product: warning.product })
}

export function labourDetailsText(
  labour: OperationLabour | null | undefined,
  lang: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string | null {
  if (labour === null || labour === undefined) return null
  return t("journal.labourDetails", {
    count: formatNumber(labour.headcount, 0, lang),
    hours: formatNumber(asNumber(labour.total_hours), 1, lang),
  })
}

export function machinesDetailsText(
  machines: OperationMachine[] | null | undefined,
  lang: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string | null {
  if (machines === null || machines === undefined || machines.length === 0) return null
  return machines
    .map((item) => {
      const hours = formatNumber(asNumber(item.hours), 1, lang)
      if (item.fuel_l !== null) {
        return t("journal.machineDetailsFuel", {
          machine: item.name,
          hours,
          fuel: formatNumber(asNumber(item.fuel_l), 1, lang),
        })
      }
      return t("journal.machineDetails", {
        machine: item.name,
        hours,
      })
    })
    .join(" · ")
}