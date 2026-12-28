import type { WorkerRole } from "../team/types"
import type { PriceResource } from "./types"

export type CostSettings = { count_labour: boolean; count_equipment: boolean; version: number }

export type MachineRate = {
  id: string
  resource: "machine_h"
  machine_id: string
  machine_name: string
  valid_from: string
  dzd_per_h: string | null
  version: number
}

export type WorkerRate = {
  id: string
  resource: "labour_h"
  worker_id: string | null
  worker_name: string | null
  role: WorkerRole | null
  valid_from: string
  dzd_per_h: string | null
  version: number
}

export const costSettingsKey = (farmId: string | null) => ["cost-settings", farmId]

/** Hour prices are stored with the work they valued; other prices recompute past costs (D-131). */
export const isHourPrice = (resource: PriceResource) => resource === "labour_h" || resource === "machine_h"
