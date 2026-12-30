export type WaterPeriod = "week" | "month" | "season"

/** Sunday–Saturday of the farm-local week that contains `todayIso` (urgent fix 5). */
export { weekRange } from "../../lib/weeks"

/** Calendar month that contains `todayIso`, in the farm-local date. */
export function monthRange(todayIso: string): { from: string; to: string } {
  const [yearText, monthText] = todayIso.split("-")
  const year = Number(yearText)
  const month = Number(monthText)
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return {
    from: `${yearText}-${monthText}-01`,
    to: `${yearText}-${monthText}-${String(last).padStart(2, "0")}`,
  }
}
