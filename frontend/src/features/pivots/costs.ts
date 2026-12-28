import { useQuery } from "@tanstack/react-query"
import { apiGet } from "../../lib/api"
import type { UnitMismatch } from "../inventories/types"
import { pivotKey, pivotPath } from "./api"

/** A calendar-year season, or free dates (both ends included). */
export type Period = { season: number } | { from: string; to: string }

export type PivotCostFigures = {
  totals_dzd: Record<string, string | null>
  total_dzd: string | null
  per_ha_dzd: string | null
  per_mm_dzd: string | null
  net_area_ha: string | null
  mm_applied: string | null
  run_hours: string | null
  diesel_l: string | null
  diesel_l_h: string | null
  genset_shared: boolean
  genset_counted: boolean
  /** The genset amount is estimated: a run on a shared genset has no start time. */
  genset_estimated: boolean
  missing_prices: string[]
  /** Above 0 the figure is partial; per mm counts only the running costs' items. */
  unpriced_count: number
  per_mm_unpriced_count: number
  source: "calculated"
  money_hidden?: boolean
}

type PeriodInfo = {
  period_from: string
  period_to: string
  labour_counted: boolean
  equipment_counted: boolean
}

export type PivotCosts = PivotCostFigures &
  PeriodInfo & { block_id: string; pivot_name: string; unit_mismatches: UnitMismatch[] }

export type PivotCompareRow = PivotCostFigures & {
  block_id: string
  block_name: string
  pivot_name: string
}
export type PivotCompare = PeriodInfo & { pivots: PivotCompareRow[] }

/**
 * Cost sources in their fixed order, running costs first. Each keeps its color whatever the
 * others are (dataviz categorical palette, light surface, validated in this order).
 */
export const COST_SOURCES = [
  { id: "diesel", color: "#257de0" },
  { id: "genset", color: "#f47230" },
  { id: "labour", color: "#00b894" },
  { id: "inputs", color: "#f2a600" },
  { id: "sprays", color: "#ee7fac" },
  { id: "equipment", color: "#008a17" },
  { id: "fuel", color: "#6a4ce2" },
  { id: "water", color: "#ec4647" },
] as const

function periodQuery(period: Period): string {
  return "season" in period ? `season=${period.season}` : `from=${period.from}&to=${period.to}`
}

/** `period` is null while the chosen dates are incomplete. */
export function usePivotCosts(blockId: string, period: Period | null) {
  return useQuery({
    queryKey: [...pivotKey(blockId), "costs", period],
    queryFn: () =>
      apiGet<PivotCosts>(`${pivotPath(blockId)}/costs?${period === null ? "" : periodQuery(period)}`),
    enabled: period !== null,
  })
}

export function usePivotCompare(farmId: string | null, period: Period | null) {
  return useQuery({
    queryKey: ["pivot-compare", farmId, period],
    queryFn: () =>
      apiGet<PivotCompare>(
        `/v1/farms/${farmId}/pivots/compare?${period === null ? "" : periodQuery(period)}`,
      ),
    enabled: farmId !== null && period !== null,
  })
}
