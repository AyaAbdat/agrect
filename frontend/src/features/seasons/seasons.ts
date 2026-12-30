import { useQuery } from "@tanstack/react-query"
import { apiGet } from "../../lib/api"

/**
 * Seasons by harvest year (D-142). A season belongs to a crop: it starts on the day the farmer
 * set for that crop (default 1 September) and is named by the year it ends, shown with its span:
 * "2027 (2026-2027)". A season starting on 1 January is a calendar year: "2027".
 */
export type SeasonStart = { month: number; day: number }

export const DEFAULT_START: SeasonStart = { month: 9, day: 1 }

export type CropSeason = {
  crop_id: string
  crop_code: string
  crop_name: Record<string, string>
  month: number
  day: number
  source: "entered" | "default"
  on_farm: boolean
  current: number
  current_start: string
  current_end: string
}

export type SeasonStarts = {
  default: SeasonStart
  default_current: number
  crops: CropSeason[]
}

export const seasonStartsKey = (farmId: string | null) => ["season-starts", farmId] as const

export function useSeasonStarts(farmId: string | null) {
  return useQuery({
    queryKey: seasonStartsKey(farmId),
    queryFn: () => apiGet<SeasonStarts>(`/v1/farms/${farmId}/season-starts`),
    enabled: farmId !== null,
    staleTime: 5 * 60 * 1000,
  })
}

function isCalendar(start: SeasonStart): boolean {
  return start.month === 1 && start.day === 1
}

function daysIn(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

function startIn(year: number, start: SeasonStart): string {
  const day = Math.min(start.day, daysIn(year, start.month))
  return `${year}-${String(start.month).padStart(2, "0")}-${String(day).padStart(2, "0")}`
}

/** Season (the year it ends) that an ISO date falls in. */
export function seasonOf(iso: string, start: SeasonStart = DEFAULT_START): number {
  const year = Number(iso.slice(0, 4))
  if (isCalendar(start)) return year
  return iso >= startIn(year, start) ? year + 1 : year
}

/** First and last day (ISO) of a season. */
export function seasonBounds(label: number, start: SeasonStart = DEFAULT_START): { from: string; to: string } {
  if (isCalendar(start)) return { from: `${label}-01-01`, to: `${label}-12-31` }
  const next = startIn(label, start)
  const end = new Date(`${next}T12:00:00Z`)
  end.setUTCDate(end.getUTCDate() - 1)
  return { from: startIn(label - 1, start), to: end.toISOString().slice(0, 10) }
}

/** "2027 (2026-2027)", or "2027" for a calendar-year season. Western digits in every language. */
export function seasonText(label: number, start: SeasonStart = DEFAULT_START): string {
  return isCalendar(start) ? String(label) : `${label} (${label - 1}-${label})`
}

export function startForCrop(data: SeasonStarts | undefined, cropId: string | null | undefined): SeasonStart {
  if (cropId == null) return DEFAULT_START
  const row = data?.crops.find((crop) => crop.crop_id === cropId)
  return row === undefined ? DEFAULT_START : { month: row.month, day: row.day }
}

/** Seasons to offer in a picker: next season, this one and the four before, newest first. */
export function seasonChoices(current: number): number[] {
  return [current + 1, current, current - 1, current - 2, current - 3, current - 4]
}

/** The season ``today`` falls in for a crop on this farm (D-142); null until both are known. */
export function useCropSeason(
  farmId: string | null,
  cropId: string | null | undefined,
  today: string | null,
): number | null {
  const starts = useSeasonStarts(farmId)
  if (today === null || starts.data === undefined) return null
  return seasonOf(today, startForCrop(starts.data, cropId))
}
