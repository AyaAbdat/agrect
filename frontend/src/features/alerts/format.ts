import type { TFunction } from "i18next"
import { UNIT_HOURS } from "../../lib/units"
import { asNumber, formatMediumDate } from "../weather/format"
import type { AlertCount, AlertItem, AlertSeverity } from "./types"

export function highestSeverity(count: AlertCount | undefined): AlertSeverity | null {
  if (count === undefined || count.total === 0) return null
  if (count.critical > 0) return "critical"
  if (count.warning > 0) return "warning"
  if (count.info > 0) return "info"
  return null
}

export function formatDateTime(iso: string, timeZone: string, lang: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return "—"
  return new Intl.DateTimeFormat(`${lang}-u-nu-latn`, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(date)
}

export function formatParamNumber(
  value: string | null | undefined,
  maxDecimals: number,
  lang: string,
): string {
  const parsed = asNumber(value)
  if (parsed === null) return "—"
  return new Intl.NumberFormat(`${lang}-u-nu-latn`, {
    minimumFractionDigits: 0,
    maximumFractionDigits: maxDecimals,
  }).format(parsed)
}

function textParam(value: string | null | undefined): string {
  return value ?? ""
}

function dateParam(value: string | null | undefined, lang: string): string {
  if (value === null || value === undefined || value === "") return "—"
  return formatMediumDate(value, lang)
}

function formatDueDetail(
  nextDueH: string | null | undefined,
  nextDueDate: string | null | undefined,
  lang: string,
): string {
  const parts: string[] = []
  if (nextDueH !== null && nextDueH !== undefined && nextDueH !== "") {
    parts.push(`${formatParamNumber(nextDueH, 1, lang)} ${UNIT_HOURS}`)
  }
  if (nextDueDate !== null && nextDueDate !== undefined && nextDueDate !== "") {
    parts.push(dateParam(nextDueDate, lang))
  }
  return parts.join(" · ")
}

export function formatAlertMessage(
  alert: AlertItem,
  t: TFunction,
  lang: string,
  timeZone: string,
): string {
  const params = alert.params
  switch (alert.message_code) {
    case "alert.irrigate_soon": {
      const hasValues =
        params.depletion_mm !== null &&
        params.depletion_mm !== undefined &&
        params.raw_mm !== null &&
        params.raw_mm !== undefined
      if (!hasValues) {
        return t("alerts.messages.irrigateSoonSimple", {
          date: dateParam(params.date, lang),
        })
      }
      return t("alerts.messages.irrigateSoon", {
        date: dateParam(params.date, lang),
        depletion: formatParamNumber(params.depletion_mm, 1, lang),
        raw: formatParamNumber(params.raw_mm, 1, lang),
      })
    }
    case "alert.frost_forecast":
      return t("alerts.messages.frostForecast", {
        firstHour:
          params.first_hour !== null && params.first_hour !== undefined
            ? formatDateTime(params.first_hour, timeZone, lang)
            : "—",
        minTemp: formatParamNumber(params.min_temp_c, 1, lang),
        threshold: formatParamNumber(params.threshold_c, 1, lang),
      })
    case "alert.heat_forecast":
      return t("alerts.messages.heatForecast", {
        firstHour:
          params.first_hour !== null && params.first_hour !== undefined
            ? formatDateTime(params.first_hour, timeZone, lang)
            : "—",
        maxTemp: formatParamNumber(params.max_temp_c, 1, lang),
        threshold: formatParamNumber(params.threshold_c, 1, lang),
      })
    case "alert.maintenance_due": {
      const due = formatDueDetail(params.next_due_h, params.next_due_date, lang)
      if (due === "") {
        return t("alerts.messages.maintenanceDueSimple", {
          machine: textParam(params.machine),
          task: textParam(params.task),
        })
      }
      return t("alerts.messages.maintenanceDue", {
        machine: textParam(params.machine),
        task: textParam(params.task),
        due,
      })
    }
    case "alert.maintenance_overdue": {
      const due = formatDueDetail(params.next_due_h, params.next_due_date, lang)
      if (due === "") {
        return t("alerts.messages.maintenanceOverdueSimple", {
          machine: textParam(params.machine),
          task: textParam(params.task),
        })
      }
      return t("alerts.messages.maintenanceOverdue", {
        machine: textParam(params.machine),
        task: textParam(params.task),
        due,
      })
    }
    case "alert.reentry_active": {
      const product = textParam(params.product)
      const end =
        params.end !== null && params.end !== undefined
          ? formatDateTime(params.end, timeZone, lang)
          : "—"
      if (product === "") {
        return t("alerts.messages.reentryActiveSimple", { end })
      }
      return t("alerts.messages.reentryActive", { end, product })
    }
    case "alert.phi_active": {
      const product = textParam(params.product)
      const endDate = dateParam(params.end_date, lang)
      if (product === "") {
        return t("alerts.messages.phiActiveSimple", { endDate })
      }
      return t("alerts.messages.phiActive", { endDate, product })
    }
    case "alert.low_stock": {
      const rawUnit = textParam(params.unit)
      const unit = rawUnit === "" ? "" : t(`journal.units.${rawUnit}`, { defaultValue: rawUnit })
      return t("alerts.messages.lowStock", {
        product: textParam(params.product),
        onHand: formatParamNumber(params.on_hand, 2, lang),
        minStock: formatParamNumber(params.min_stock, 2, lang),
        unit,
      })
    }
    case "alert.pest_above_threshold":
      return t("alerts.messages.pestAboveThreshold", {
        pest: textParam(params.pest),
        trap: textParam(params.trap),
        count: formatParamNumber(params.count, 0, lang),
        threshold: formatParamNumber(params.threshold, 2, lang),
        date: dateParam(params.date, lang),
      })
    case "alert.genset_problem":
      return t("alerts.messages.gensetProblem", {
        machine: textParam(params.machine),
        block: textParam(params.block),
      })
    case "alert.weather_stale": {
      const staleHours = formatParamNumber(params.stale_hours, 0, lang)
      if (params.last_refresh === null || params.last_refresh === undefined || params.last_refresh === "") {
        return t("alerts.messages.weatherStaleNever", { staleHours })
      }
      return t("alerts.messages.weatherStale", {
        lastRefresh: formatDateTime(params.last_refresh, timeZone, lang),
        staleHours,
      })
    }
    default:
      return t("alerts.messages.unknown", { code: alert.message_code })
  }
}

/** An in-app link an alert carries in its params (genset problem -> the genset's history). */
export function alertLink(params: Record<string, string | null | undefined>): string | null {
  const link = params.link
  return typeof link === "string" && link.startsWith("/team/machines/") ? link : null
}
