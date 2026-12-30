/**
 * Farm weeks run Sunday to Saturday; Friday and Saturday are the weekend (urgent fix 5).
 * Every calendar, "this week" filter and weekly total uses these helpers.
 * Crop-plan rows keep their stored Monday keys.
 */

function utcDay(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number)
  return new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, day ?? 1))
}

function toIso(date: Date): string {
  return date.toISOString().slice(0, 10)
}

export function addDays(iso: string, days: number): string {
  const date = utcDay(iso)
  date.setUTCDate(date.getUTCDate() + days)
  return toIso(date)
}

/** 0 = Sunday … 6 = Saturday. */
export function weekdayOf(iso: string): number {
  return utcDay(iso).getUTCDay()
}

/** Friday or Saturday. */
export function isWeekend(iso: string): boolean {
  const day = weekdayOf(iso)
  return day === 5 || day === 6
}

/** Column index in a Sunday-first week is the JS weekday itself. */
export const WEEKEND_COLUMNS = [5, 6] as const

export function sundayOf(iso: string): string {
  return addDays(iso, -weekdayOf(iso))
}

/** Sunday–Saturday of the week that contains `todayIso`. */
export function weekRange(todayIso: string): { from: string; to: string } {
  const from = sundayOf(todayIso)
  return { from, to: addDays(from, 6) }
}

/** The current week and the `count - 1` weeks before it, Sunday to Saturday. */
export function lastWeeksRange(todayIso: string, count: number): { from: string; to: string } {
  const current = weekRange(todayIso)
  return { from: addDays(current.from, -7 * (count - 1)), to: current.to }
}

/** Week of the year, weeks starting Sunday; week 1 is the week that holds 1 January. */
export function weekNumber(iso: string): number {
  const sunday = sundayOf(iso)
  const year = addDays(sunday, 6).slice(0, 4)
  const firstSunday = sundayOf(`${year}-01-01`)
  const days = (utcDay(sunday).getTime() - utcDay(firstSunday).getTime()) / 86_400_000
  return Math.round(days / 7) + 1
}
