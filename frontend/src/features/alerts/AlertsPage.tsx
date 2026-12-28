import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import { farmToday, formatMediumDate } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass, outlineBtn } from "../weather/ui"
import { alertLink, formatAlertMessage, formatDateTime } from "./format"
import type { AlertItem, AlertList } from "./types"

type FarmBrief = { timezone: string }
type Task = {
  id: string
  title: string
  block_name: string | null
  worker_name: string | null
  due_on: string | null
  overdue: boolean
  status: "todo" | "doing" | "done"
}

const BORDER: Record<string, string> = {
  critical: "border-[#FCA5A5]",
  warning: "border-[#FCD34D]",
  info: "border-line",
}

function Empty({ title, text }: { title: string; text: string }) {
  return (
    <div className="flex flex-col items-center gap-2 py-12 text-center">
      <span className="flex size-10 items-center justify-center rounded-xl bg-mint text-[18px] font-bold text-pri">
        +
      </span>
      <p className="text-[15px] font-bold">{title}</p>
      <p className="max-w-[320px] text-[13px] text-mut">{text}</p>
    </div>
  )
}

export function AlertsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<"alerts" | "tasks">("alerts")
  const [error, setError] = useState<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmBrief>(`/v1/farms/${farmId}`),
    enabled: farmId !== "",
  })
  const alertsQuery = useQuery({
    queryKey: ["alerts", farmId, "list", "all"],
    queryFn: () => apiGet<AlertList>(`/v1/farms/${farmId}/alerts`),
    enabled: farmId !== "",
  })
  const tasksQuery = useQuery({
    queryKey: ["tasks", farmId, ""],
    queryFn: () => apiGet<{ tasks: Task[] }>(`/v1/farms/${farmId}/tasks`),
    enabled: farmId !== "",
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== "",
  })
  const blockNames = useMemo(
    () => new Map((blocksQuery.data ?? []).map((block) => [block.id, block.name])),
    [blocksQuery.data],
  )

  if (alertsQuery.isPending || farmQuery.isPending) return <PageSkeleton />
  if (alertsQuery.isError || farmQuery.isError) {
    return <LoadError onRetry={() => void alertsQuery.refetch()} />
  }
  const timeZone = farmQuery.data.timezone
  const today = farmToday(timeZone)
  const alerts = alertsQuery.data.alerts
  const needsAction = alerts.filter((a) => a.severity !== "info")
  const notices = alerts.filter((a) => a.severity === "info")
  const tasksToday = (tasksQuery.data?.tasks ?? []).filter(
    (task) => task.status !== "done" && task.due_on !== null && task.due_on <= today,
  )

  async function acknowledge(alert: AlertItem) {
    setError(null)
    try {
      await apiSend("POST", `/v1/farms/${farmId}/alerts/${alert.id}/acknowledge`, undefined, {
        "If-Match": String(alert.version),
      })
    } catch (err: unknown) {
      setError(
        err instanceof ApiError && err.status === 409 && err.code === "conflict.version"
          ? "alerts.errors.conflict"
          : err instanceof ApiError && err.status === 409
            ? null
            : "alerts.errors.acknowledge",
      )
    }
    void queryClient.invalidateQueries({ queryKey: ["alerts", farmId] })
  }

  const card = (alert: AlertItem) => {
    const blockName = alert.block_id !== null ? blockNames.get(alert.block_id) : undefined
    return (
      <article key={alert.id} className={`rounded-2xl border bg-white p-3.5 ${BORDER[alert.severity]}`}>
        <p className="text-[13px] font-medium">{formatAlertMessage(alert, t, lang, timeZone)}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-mut">
          <span className="font-semibold">{t(`alerts.severity.${alert.severity}`)}</span>
          {alert.block_id !== null && blockName !== undefined ? (
            <Link to={`/blocks/${alert.block_id}/overview`} className="font-semibold text-pri hover:underline">
              {blockName}
            </Link>
          ) : null}
          {alertLink(alert.params) !== null ? (
            <Link to={alertLink(alert.params) ?? "/"} className="font-semibold text-pri hover:underline">
              {t("alerts.openGenset")}
            </Link>
          ) : null}
          <span>{t("alerts.firstSeen", { time: formatDateTime(alert.first_seen, timeZone, lang) })}</span>
          {alert.state === "open" ? (
            <button
              type="button"
              className="ms-auto rounded-full border border-line px-3 py-1 text-[12px] font-semibold text-pri"
              onClick={() => void acknowledge(alert)}
            >
              {t("alerts.acknowledge")}
            </button>
          ) : (
            <span className="ms-auto">{t("alerts.acknowledged")}</span>
          )}
        </div>
      </article>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader crumb={t("nav.today")} title={t("alertsPage.title")} sub={t("alertsPage.sub")} />
      <nav className="flex gap-1 border-b border-line">
        {(["alerts", "tasks"] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px px-3 py-2 text-[13px] font-semibold ${
              tab === key ? "border-b-2 border-pri text-text" : "text-mut"
            }`}
          >
            {t(`alertsPage.tabs.${key}`)}
          </button>
        ))}
      </nav>
      {error !== null ? <p className="text-[12px] text-red">{t(error)}</p> : null}

      {tab === "alerts" ? (
        <div className="grid grid-cols-2 gap-4">
          <section className={cardClass}>
            <h2 className="mb-3 text-[15px] font-bold">{t("alertsPage.needsAction")}</h2>
            {needsAction.length === 0 ? (
              <Empty title={t("alertsPage.noAlerts")} text={t("alertsPage.noAlertsText")} />
            ) : (
              <div className="flex flex-col gap-2.5">{needsAction.map(card)}</div>
            )}
          </section>
          <section className={cardClass}>
            <h2 className="mb-3 text-[15px] font-bold">{t("alertsPage.notices")}</h2>
            {notices.length === 0 ? (
              <Empty title={t("alertsPage.noNotices")} text={t("alertsPage.noNoticesText")} />
            ) : (
              <div className="flex flex-col gap-2.5">{notices.map(card)}</div>
            )}
          </section>
        </div>
      ) : null}

      <section className={cardClass}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[15px] font-bold">{t("alertsPage.tasksToday")}</h2>
          <Link to="/team" className={`inline-flex items-center ${outlineBtn}`}>
            {t("alertsPage.openBoard")}
          </Link>
        </div>
        {tasksToday.length === 0 ? (
          <p className="py-6 text-center text-[13px] font-semibold">{t("alertsPage.noTasks")}</p>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-[11px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start">{t("tasks.fields.title")}</th>
                <th className="py-2 pe-3 text-start">{t("tasks.fields.block")}</th>
                <th className="py-2 pe-3 text-start">{t("alertsPage.who")}</th>
                <th className="py-2 pe-3 text-start">{t("alertsPage.when")}</th>
                <th className="py-2 text-start">{t("tasks.fields.status")}</th>
              </tr>
            </thead>
            <tbody>
              {tasksToday.map((task) => (
                <tr key={task.id} className="border-b border-line last:border-b-0">
                  <td className="py-2.5 pe-3 font-semibold">{task.title}</td>
                  <td className="py-2.5 pe-3">{task.block_name ?? "—"}</td>
                  <td className="py-2.5 pe-3">{task.worker_name ?? t("tasks.everyone")}</td>
                  <td className={`py-2.5 pe-3 ${task.overdue ? "font-semibold text-red" : ""}`}>
                    {task.due_on === null ? "—" : formatMediumDate(task.due_on, lang)}
                  </td>
                  <td className="py-2.5">{t(`tasks.columns.${task.status}`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
