import { useQuery } from "@tanstack/react-query"
import { ApiError, apiGet } from "../../lib/api"
import type { Calibration, Pivot, PivotHistoryRow, PivotLogList, PivotWrite, UpkeepList } from "./types"

export const pivotKey = (blockId: string) => ["pivot", blockId] as const
export const calibrationKey = (blockId: string) => ["pivot", blockId, "calibration"] as const
export const historyKey = (blockId: string) => ["pivot", blockId, "history"] as const
export const logsKey = (blockId: string) => ["pivot", blockId, "logs"] as const
export const upkeepKey = (machineId: string) => ["machine", machineId, "upkeep"] as const
export const speedKey = (blockId: string, pct: number) => ["pivot", blockId, "speed", pct] as const

export const pivotPath = (blockId: string) => `/v1/blocks/${blockId}/pivot`

/** The pivot settings, or null when none are saved yet (the API answers 404 pivot.not_set). */
export async function fetchPivot(blockId: string): Promise<Pivot | null> {
  try {
    return await apiGet<Pivot>(pivotPath(blockId))
  } catch (error) {
    if (error instanceof ApiError && error.status === 404 && error.code === "pivot.not_set") {
      return null
    }
    throw error
  }
}

export function usePivot(blockId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: pivotKey(blockId ?? ""),
    queryFn: () => fetchPivot(blockId ?? ""),
    enabled: blockId !== undefined && enabled,
  })
}

export function useCalibration(blockId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: calibrationKey(blockId ?? ""),
    queryFn: () => apiGet<Calibration>(`${pivotPath(blockId ?? "")}/calibration`),
    enabled: blockId !== undefined && enabled,
  })
}

export function usePivotHistory(blockId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: historyKey(blockId ?? ""),
    queryFn: () => apiGet<PivotHistoryRow[]>(`${pivotPath(blockId ?? "")}/history`),
    enabled: blockId !== undefined && enabled,
  })
}

export function usePivotLogs(blockId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: logsKey(blockId ?? ""),
    queryFn: () => apiGet<PivotLogList>(`${pivotPath(blockId ?? "")}/logs`),
    enabled: blockId !== undefined && enabled,
  })
}

export function useUpkeep(machineId: string | null | undefined, enabled = true) {
  return useQuery({
    queryKey: upkeepKey(machineId ?? ""),
    queryFn: () => apiGet<UpkeepList>(`/v1/machines/${machineId ?? ""}/upkeep`),
    enabled: machineId !== null && machineId !== undefined && enabled,
  })
}

/** The full PUT body from saved settings, with some fields changed (PUT replaces them all). */
export function pivotWrite(pivot: Pivot | null, changes: Partial<PivotWrite>, name: string): PivotWrite {
  return {
    name: pivot?.name ?? name,
    default_direction: pivot?.default_direction ?? "forward",
    flow_l_s: pivot?.flow_l_s ?? null,
    nozzle_count: pivot?.nozzle_count === null || pivot === null ? null : String(pivot.nozzle_count),
    nozzle_type: pivot?.nozzle_type ?? null,
    pressure_bar: pivot?.pressure_bar ?? null,
    end_gun: pivot?.end_gun ?? null,
    overhang_m: pivot?.overhang_m ?? null,
    fertigation_tank_l: pivot?.fertigation_tank_l ?? null,
    genset_machine_id: pivot?.genset_machine_id ?? null,
    ...changes,
  }
}

const PIVOT_ERROR_KEYS: Record<string, string> = {
  "pivot.no_drip": "pivots.errors.noDrip",
  "pivot.not_a_pivot": "pivots.errors.notAPivot",
  "pivot.genset_not_found": "pivots.errors.gensetNotFound",
  "pivot.duplicate_speed": "pivots.errors.duplicateSpeed",
  "pivot.speed_pct_range": "pivots.errors.speedRange",
  "pivot.settings_required": "pivots.errors.settingsRequired",
  "pivot.circle_required": "pivots.errors.circleRequired",
  "pivot.not_set": "pivots.errors.notSet",
  "block.circle_center_required": "pivots.errors.centerRequired",
  "block.circle_edge_required": "pivots.errors.edgeRequired",
  "block.circle_radius_zero": "pivots.errors.radiusZero",
  "block.circle_outline_not_allowed": "pivots.errors.save",
  "block.circle_inputs_need_circle": "pivots.errors.save",
  "record.reason_required": "pivots.errors.reasonRequired",
  "block.name_required": "blocks.errors.nameRequired",
  "block.name_taken": "blocks.errors.nameTaken",
  "block.net_area_must_be_positive": "blocks.errors.netPositive",
  "block.net_area_exceeds_gross": "blocks.errors.netExceedsGross",
  "block.outline_required": "pivots.errors.circleRequired",
  "block.net_area_required": "pivots.errors.netAreaRequired",
  "block.crop_required": "pivots.errors.cropRequired",
  "pivot.sowing_year_required": "pivots.errors.sowingYear",
  "catalog.crop_not_found": "blocks.errors.cropNotFound",
  "catalog.variety_not_found": "blocks.errors.varietyNotFound",
  "pivot_log.hours_or_circles": "pivots.logs.errors.hoursOrCircles",
  "pivot_log.products_required": "pivots.logs.errors.productsRequired",
  "pivot_log.products_only_fertigation": "pivots.logs.errors.productsOnlyFertigation",
  "pivot_log.tank_only_fertigation": "pivots.logs.errors.tankOnlyFertigation",
  "pivot_log.product_unknown": "pivots.logs.errors.productUnknown",
  "pivot_log.unit_mismatch": "pivots.logs.errors.unitMismatch",
  "pivot_log.hour_meter_below_zero": "pivots.logs.errors.meterBelowZero",
  "pivot_log.not_found": "pivots.logs.errors.notFound",
  "upkeep.fuel_required": "pivots.upkeep.errors.fuelRequired",
  "upkeep.fuel_only_refuel": "pivots.upkeep.errors.fuelOnlyRefuel",
  "done_by.unknown": "pivots.logs.errors.doneBy",
  "conflict.version": "pivots.errors.conflict",
  "conflict.version_required": "pivots.errors.conflict",
}

export function pivotErrorKey(code: string): string {
  return PIVOT_ERROR_KEYS[code] ?? "pivots.errors.save"
}

/** One translated message per error: the field messages, or the general one. */
export function errorMessages(error: unknown): { fields: Record<string, string>; general: string | null } {
  if (error instanceof ApiError) {
    if (error.status === 409 || error.status === 428) {
      return { fields: {}, general: "pivots.errors.conflict" }
    }
    if (error.status === 403) return { fields: {}, general: "pivots.errors.denied" }
    const entries = Object.entries(error.fields)
    if (entries.length > 0) {
      return {
        fields: Object.fromEntries(entries.map(([field, code]) => [field, pivotErrorKey(code)])),
        general: null,
      }
    }
    return { fields: {}, general: pivotErrorKey(error.code) }
  }
  return { fields: {}, general: "pivots.errors.save" }
}
