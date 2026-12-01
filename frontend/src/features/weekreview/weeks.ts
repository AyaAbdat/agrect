import { formatAxisDate, formatMediumDate, shiftIsoDate } from "../weather/format"

export type WeekOption = {
  weekStart: string
  weekEnd: string
}

function isoWeekdayOffset(isoDate: string): number {
  const [year, month, day] = isoDate.split("-").map(Number)
  const utc = new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, day ?? 1))
  // Convert JS Sunday=0..Saturday=6 into Monday=0..Sunday=6.
  return (utc.getUTCDay() + 6) % 7
}

/**
 * Returns the last `count` complete Monday–Sunday weeks strictly before the
 * week containing `todayIso`, ordered most recent first.
 */
export function buildLastCompleteWeeks(todayIso: string, count = 12): WeekOption[] {
  const currentWeekMonday = shiftIsoDate(todayIso, -isoWeekdayOffset(todayIso))
  const lastCompleteMonday = shiftIsoDate(currentWeekMonday, -7)
  const weeks: WeekOption[] = []
  for (let i = 0; i < count; i += 1) {
    const weekStart = shiftIsoDate(lastCompleteMonday, -7 * i)
    const weekEnd = shiftIsoDate(weekStart, 6)
    weeks.push({ weekStart, weekEnd })
  }
  return weeks
}

/**
 * Formats a Monday–Sunday week range using Western digits (`-u-nu-latn`).
 */
export function formatWeekRange(weekStart: string, weekEnd: string, lang: string): string {
  const sameYear = weekStart.slice(0, 4) === weekEnd.slice(0, 4)
  const startLabel = sameYear ? formatAxisDate(weekStart, lang) : formatMediumDate(weekStart, lang)
  const endLabel = formatMediumDate(weekEnd, lang)
  return `${startLabel} – ${endLabel}`
}
