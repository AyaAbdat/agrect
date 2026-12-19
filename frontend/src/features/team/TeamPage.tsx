import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useSearchParams } from "react-router"
import { PageHeader } from "../weather/ui"
import { AttendanceTab } from "./AttendanceTab"
import { LabourNormsTab } from "./LabourNormsTab"
import { MachinesTab } from "./MachinesTab"
import { TasksTab } from "./TasksTab"
import { PeopleTab } from "./PeopleTab"
import { useAuth } from "../../app/auth"

type Tab = "tasks" | "people" | "attendance" | "norms" | "machines"

function initialTab(param: string | null): Tab {
  if (param === "workers" || param === "people") return "people"
  if (param === "attendance" || param === "norms" || param === "machines") {
    return param
  }
  return "tasks"
}

export function TeamPage() {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const { access } = useAuth()
  const team = access.parts.includes("team_tasks")
  const tabs: { id: Tab; label: string }[] = [
    { id: "tasks" as Tab, label: t("team.tabs.tasks"), show: team || access.actions.includes("add_missions") },
    { id: "people" as Tab, label: t("team.tabs.people"), show: team },
    { id: "attendance" as Tab, label: t("team.tabs.attendance"), show: team || access.actions.includes("set_attendance") },
    { id: "norms" as Tab, label: t("team.tabs.norms"), show: team },
    { id: "machines" as Tab, label: t("team.tabs.machines"), show: team || access.parts.includes("pivots_gensets") },
  ].filter((item) => item.show)
  const [chosen, setTab] = useState<Tab>(() => initialTab(searchParams.get("tab")))
  const tab = tabs.some((item) => item.id === chosen) ? chosen : (tabs[0]?.id ?? "tasks")
  function selectTab(next: Tab) {
    setTab(next)
    if (next === "tasks") {
      setSearchParams({}, { replace: true })
    } else {
      setSearchParams({ tab: next }, { replace: true })
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("nav.plansAndTeam")}
        title={t("team.title")}
        sub={t("team.sub")}
      />
      <div className="flex gap-1 border-b border-line">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => selectTab(item.id)}
            className={`-mb-px border-b-2 px-3 py-2 text-[13px] font-semibold ${
              tab === item.id ? "border-pri text-pri" : "border-transparent text-mut"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
      {tab === "tasks" ? (
        <TasksTab />
      ) : tab === "people" ? (
        <PeopleTab />
      ) : tab === "attendance" ? (
        <AttendanceTab />
      ) : tab === "norms" ? (
        <LabourNormsTab />
      ) : (
        <MachinesTab />
      )}
    </div>
  )
}
