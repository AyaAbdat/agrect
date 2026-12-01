export type Phase = "mvp" | "phase2"

export type NavItem = {
  to: string
  labelKey: string
  phase: Phase
}

export const farmNav: NavItem[] = [
  { to: "/today", labelKey: "nav.today", phase: "mvp" },
  { to: "/blocks", labelKey: "nav.blocks", phase: "mvp" },
  { to: "/station", labelKey: "nav.station", phase: "mvp" },
  { to: "/season-timeline", labelKey: "nav.seasonTimeline", phase: "mvp" },
  { to: "/scores", labelKey: "nav.scores", phase: "phase2" },
  { to: "/compare", labelKey: "nav.compare", phase: "mvp" },
  { to: "/dashboards", labelKey: "nav.dashboards", phase: "mvp" },
  { to: "/week-review", labelKey: "nav.weekReview", phase: "mvp" },
  { to: "/harvest", labelKey: "nav.harvest", phase: "mvp" },
  { to: "/records", labelKey: "nav.records", phase: "mvp" },
  { to: "/compliance", labelKey: "nav.compliance", phase: "mvp" },
  { to: "/costs", labelKey: "nav.costs", phase: "mvp" },
  { to: "/alerts", labelKey: "nav.alerts", phase: "mvp" },
]

export const blockNav: { segment: string; labelKey: string; phase: Phase }[] = [
  { segment: "overview", labelKey: "nav.overview", phase: "mvp" },
  { segment: "weather", labelKey: "nav.weather", phase: "mvp" },
  { segment: "soil-water", labelKey: "nav.soilWater", phase: "mvp" },
  { segment: "stages", labelKey: "nav.stages", phase: "mvp" },
  { segment: "pests", labelKey: "nav.pests", phase: "phase2" },
  { segment: "maps", labelKey: "nav.maps", phase: "mvp" },
  { segment: "journal", labelKey: "nav.journal", phase: "mvp" },
  { segment: "setup", labelKey: "nav.setup", phase: "mvp" },
]

export const plansNav: NavItem[] = [
  { to: "/plans", labelKey: "nav.plans", phase: "mvp" },
  { to: "/team", labelKey: "nav.team", phase: "mvp" },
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
