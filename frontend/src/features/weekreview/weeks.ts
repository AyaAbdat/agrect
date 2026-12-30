import { sundayOf } from "../../lib/weeks"
import { formatAxisDate, formatMediumDate, shiftIsoDate } from "../weather/format"

export type WeekOption = {
  weekStart: string
  weekEnd: string
}

/**
 * Returns the last `count` complete Sunday–Saturday weeks strictly before the
 * week containing `todayIso`, ordered most recent first (urgent fix 5).
 */
export function buildLastCompleteWeeks(todayIso: string, count = 12): WeekOption[] {
  const lastCompleteSunday = shiftIsoDate(sundayOf(todayIso), -7)
  const weeks: WeekOption[] = []
  for (let i = 0; i < count; i += 1) {
    const weekStart = shiftIsoDate(lastCompleteSunday, -7 * i)
    const weekEnd = shiftIsoDate(weekStart, 6)
    weeks.push({ weekStart, weekEnd })
  }
  return weeks
}

/**
 * Formats a Sunday–Saturday week range using Western digits (`-u-nu-latn`).
 */
export function formatWeekRange(weekStart: string, weekEnd: string, lang: string): string {
  const sameYear = weekStart.slice(0, 4) === weekEnd.slice(0, 4)
  const startLabel = sameYear ? formatAxisDate(weekStart, lang) : formatMediumDate(weekStart, lang)
  const endLabel = formatMediumDate(weekEnd, lang)
  return `${startLabel} – ${endLabel}`
}
