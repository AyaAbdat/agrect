/** Per-person access on the current farm (D-123, D-124). */

export const PARTS = [
  "blocks_maps",
  "irrigation_fertigation",
  "pivots_gensets",
  "pests_spraying",
  "growth_harvest",
  "records_compliance",
  "team_tasks",
  "farm_settings",
] as const
export type Part = (typeof PARTS)[number]

export const ACTIONS = ["add_missions", "add_logs", "set_attendance", "self_clock_in"] as const
export type Action = (typeof ACTIONS)[number]

export const MONEY = ["inputs", "fuel_genset", "wages", "sales"] as const
export type Money = (typeof MONEY)[number]

export type FarmAccess = {
  kind: "owner" | "admin" | "member"
  worker_id: string | null
  parts: Part[]
  all_blocks: boolean
  block_ids: string[]
  can_add: boolean
  actions: Action[]
  money: Money[]
  read_only: boolean
}

export const FULL_ACCESS: FarmAccess = {
  kind: "owner",
  worker_id: null,
  parts: [...PARTS],
  all_blocks: true,
  block_ids: [],
  can_add: true,
  actions: [...ACTIONS],
  money: [...MONEY],
  read_only: false,
}

export function canSee(access: FarmAccess, part: Part | null): boolean {
  return part === null || access.parts.includes(part)
}

/** True when the person may add or change records in this part (or has the action). */
export function canAdd(access: FarmAccess, part: Part | null, action?: Action): boolean {
  if (access.read_only) return false
  if (access.kind === "owner") return true
  if (action !== undefined && access.actions.includes(action)) return true
  return access.can_add && (part === null || access.parts.includes(part))
}

export function seesMoney(access: FarmAccess, kind: Money): boolean {
  return access.money.includes(kind)
}

/** Job presets: starting values only; the owner can change any switch (12 Dec design). */
export const JOB_PRESETS: Record<string, { parts: Part[]; can_add: boolean }> = {
  farm_manager: { parts: [...PARTS], can_add: true },
  agronomist: {
    parts: ["blocks_maps", "irrigation_fertigation", "pests_spraying", "growth_harvest", "records_compliance"],
    can_add: true,
  },
  irrigation_technician: { parts: ["blocks_maps", "irrigation_fertigation", "pivots_gensets"], can_add: true },
  pivot_operator: { parts: ["blocks_maps", "irrigation_fertigation", "pivots_gensets"], can_add: true },
  electrical_technician: { parts: ["pivots_gensets"], can_add: true },
  mechanic: { parts: ["pivots_gensets"], can_add: true },
  scout: { parts: ["blocks_maps", "pests_spraying"], can_add: true },
  worker: { parts: ["blocks_maps"], can_add: false },
  other: { parts: [], can_add: false },
}

export const INVITE_JOBS = [
  "farm_manager",
  "agronomist",
  "irrigation_technician",
  "pivot_operator",
  "electrical_technician",
  "mechanic",
  "scout",
  "worker",
  "other",
] as const
