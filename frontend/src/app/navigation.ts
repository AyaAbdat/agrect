import type { Action, Part } from "../lib/access"

export type Phase = "mvp" | "phase2"

export type NavItem = {
  to: string
  labelKey: string
  phase: Phase
  /** The access part that shows this item (null: every member). */
  part?: Part | null
  /** Actions that also show the item without the part. */
  actions?: Action[]
}

export const farmNav: NavItem[] = [
  { to: "/today", labelKey: "nav.today", phase: "mvp", part: null },
  { to: "/blocks", labelKey: "nav.blocks", phase: "mvp", part: "blocks_maps" },
  { to: "/station", labelKey: "nav.station", phase: "mvp", part: "irrigation_fertigation" },
  { to: "/season-timeline", labelKey: "nav.seasonTimeline", phase: "mvp", part: "growth_harvest" },
  { to: "/compare", labelKey: "nav.compare", phase: "mvp", part: "growth_harvest" },
  { to: "/dashboards", labelKey: "nav.dashboards", phase: "mvp", part: "growth_harvest" },
  { to: "/week-review", labelKey: "nav.weekReview", phase: "mvp", part: "growth_harvest" },
  { to: "/harvest", labelKey: "nav.harvest", phase: "mvp", part: "growth_harvest" },
  { to: "/records", labelKey: "nav.records", phase: "mvp", part: "records_compliance" },
  { to: "/compliance", labelKey: "nav.compliance", phase: "mvp", part: "records_compliance" },
  { to: "/catalog", labelKey: "nav.catalog", phase: "mvp", part: "pests_spraying" },
  { to: "/costs", labelKey: "nav.costs", phase: "mvp", part: null },
  { to: "/alerts", labelKey: "nav.alerts", phase: "mvp", part: null },
]

export type BlockNavItem = { segment: string; labelKey: string; phase: Phase; part: Part | null }

export const blockNav: BlockNavItem[] = [
  { segment: "overview", labelKey: "nav.overview", phase: "mvp", part: "blocks_maps" },
  { segment: "weather", labelKey: "nav.weather", phase: "mvp", part: null },
  { segment: "soil-water", labelKey: "nav.soilWater", phase: "mvp", part: "irrigation_fertigation" },
  { segment: "stages", labelKey: "nav.stages", phase: "mvp", part: "growth_harvest" },
  { segment: "pests", labelKey: "nav.pests", phase: "mvp", part: "pests_spraying" },
  { segment: "maps", labelKey: "nav.maps", phase: "mvp", part: "blocks_maps" },
  { segment: "journal", labelKey: "nav.journal", phase: "mvp", part: null },
  // Build 2 (D-142): the block's own season timeline and crop plan.
  { segment: "plan-season", labelKey: "nav.planSeason", phase: "mvp", part: "growth_harvest" },
  { segment: "setup", labelKey: "nav.setup", phase: "mvp", part: "blocks_maps" },
]

/**
 * Pivot blocks (D-127): no drip Soil-and-water pages and no drip Setup; Pivot logs (P2d),
 * Pivot costs (P3b) and Pivot settings instead.
 */
const DRIP_ONLY = new Set(["soil-water", "setup"])
export const pivotBlockNav: BlockNavItem[] = [
  ...blockNav.filter((item) => !DRIP_ONLY.has(item.segment)),
  { segment: "pivot-logs", labelKey: "nav.pivotLogs", phase: "phase2", part: "pivots_gensets" },
  { segment: "pivot-costs", labelKey: "nav.pivotCosts", phase: "mvp", part: "pivots_gensets" },
  { segment: "pivot-settings", labelKey: "nav.pivotSettings", phase: "mvp", part: "pivots_gensets" },
]

export function blockNavFor(kind: string | null | undefined): BlockNavItem[] {
  return kind === "pivot" ? pivotBlockNav : blockNav
}

export const plansNav: NavItem[] = [
  { to: "/plans", labelKey: "nav.plans", phase: "mvp", part: "growth_harvest" },
  { to: "/team", labelKey: "nav.team", phase: "mvp", part: "team_tasks", actions: ["add_missions", "set_attendance"] },
]

export const settingsNav = [
  {
    labelKey: "settings.personal",
    items: [
      { id: "profile", labelKey: "settings.profile" },
      { id: "units", labelKey: "settings.units" },
      { id: "ask", labelKey: "settings.ask" },
    ],
  },
  {
    labelKey: "settings.company",
    items: [
      { id: "team", labelKey: "settings.team" },
      { id: "inventories", labelKey: "settings.inventories" },
      { id: "ask-knowledge", labelKey: "settings.askKnowledge" },
    ],
  },
  {
    labelKey: "settings.farm",
    items: [
      { id: "workspace", labelKey: "settings.workspace" },
      { id: "farm-details", labelKey: "settings.farmDetails" },
      { id: "farm-logo", labelKey: "settings.farmLogo" },
      { id: "seasons", labelKey: "settings.seasons" },
      { id: "blocks", labelKey: "settings.blocks" },
      { id: "alerts", labelKey: "settings.alerts" },
    ],
  },
] as const

export function settingsPath(id: string): string {
  if (id === "workspace") return "/settings/workspace"
  return `/settings/${id}`
}

export function settingsTitleKey(section: string | undefined): string {
  for (const group of settingsNav) {
    for (const item of group.items) {
      if (item.id === section) return item.labelKey
    }
  }
  return "settings.title"
}

export function navAllowed(
  item: { part?: Part | null; actions?: Action[] },
  parts: readonly Part[],
  actions: readonly Action[],
): boolean {
  if (item.part === null || item.part === undefined) return true
  if (parts.includes(item.part)) return true
  return (item.actions ?? []).some((action) => actions.includes(action))
}
