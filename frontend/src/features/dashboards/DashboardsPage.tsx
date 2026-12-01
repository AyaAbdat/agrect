import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { apiGet, apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import type { FarmClock } from "../soilwater/types"
import { ConfirmDialog } from "../station/dialog"
import { farmToday } from "../weather/format"
import { LoadError, PageHeader, cardClass, primaryBtn } from "../weather/ui"
import { ChartCard } from "./ChartCard"
import { ChartDrawer } from "./ChartDrawer"
import { dashboardErrorState } from "./errors"
import type { DashboardChart, DashboardChartList, MetricOption } from "./types"

export function DashboardsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const queryClient = useQueryClient()
  const farmId = currentFarmId

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<DashboardChart | null>(null)
  const [pendingDelete, setPendingDelete] = useState<DashboardChart | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })

  const chartsQuery = useQuery({
    queryKey: ["dashboard-charts", farmId],
    queryFn: () => apiGet<DashboardChartList>(`/v1/farms/${farmId}/dashboard-charts`),
    enabled: farmId !== null,
  })

  const metricsQuery = useQuery({
    queryKey: ["series-metrics", farmId],
    queryFn: () => apiGet<MetricOption[]>(`/v1/farms/${farmId}/series/metrics`),
    enabled: farmId !== null,
  })

  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== null,
  })

  const todayIso = useMemo(
    () => (farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)),
    [farmQuery.data],
  )

  const charts = useMemo(() => {
    const list = chartsQuery.data?.charts ?? []
    return [...list].sort((left, right) => left.position - right.position)
  }, [chartsQuery.data])

  const metricsByCode = useMemo(() => {
    const map = new Map<string, MetricOption>()
    for (const metric of metricsQuery.data ?? []) {
      map.set(metric.code, metric)
    }
    return map
  }, [metricsQuery.data])

  const blockNameById = useMemo(() => {
    const map = new Map<string, string>()
    for (const block of blocksQuery.data ?? []) {
      map.set(block.id, block.name)
    }
    return map
  }, [blocksQuery.data])

  if (farmId === null) return null

  const isLoading =
    farmQuery.isPending ||
    chartsQuery.isPending ||
    metricsQuery.isPending ||
    blocksQuery.isPending
  const isError = farmQuery.isError || chartsQuery.isError || metricsQuery.isError

  function openNew() {
    setEditing(null)
    setDrawerOpen(true)
  }

  function openEdit(chart: DashboardChart) {
    setEditing(chart)
    setDrawerOpen(true)
  }

  function openDelete(chart: DashboardChart) {
    setDeleteError(null)
    setPendingDelete(chart)
  }

  async function confirmDelete() {
    if (pendingDelete === null || farmId === null) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await apiSend<void>(
        "DELETE",
        `/v1/farms/${farmId}/dashboard-charts/${pendingDelete.id}`,
        undefined,
        { "If-Match": String(pendingDelete.version) },
      )
      await queryClient.invalidateQueries({ queryKey: ["dashboard-charts", farmId] })
      setDeleting(false)
      setPendingDelete(null)
    } catch (error) {
      setDeleting(false)
      const parsed = dashboardErrorState(error)
      setDeleteError(t(parsed.form ?? "dashboards.errors.delete"))
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("dashboards.crumb")}
        title={t("nav.dashboards")}
        sub={t("dashboards.sub")}
        actions={
          <button
            type="button"
            className={`${primaryBtn} inline-flex items-center gap-1.5`}
            onClick={openNew}
          >
            <Plus className="size-4" aria-hidden="true" />
            {t("dashboards.newChart")}
          </button>
        }
      />

      {isError ? (
        <LoadError
          onRetry={() => {
            void queryClient.invalidateQueries({ queryKey: ["farm", farmId] })
            void queryClient.invalidateQueries({ queryKey: ["dashboard-charts", farmId] })
            void queryClient.invalidateQueries({ queryKey: ["series-metrics", farmId] })
            void queryClient.invalidateQueries({ queryKey: ["blocks", farmId] })
          }}
        />
      ) : isLoading || todayIso === null ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {[0, 1].map((idx) => (
            <div key={idx} className={`${cardClass} flex flex-col gap-3 p-5`}>
              <div className="h-5 w-40 animate-pulse rounded bg-[#E5E7EB]" />
              <div className="h-3.5 w-56 animate-pulse rounded bg-[#E5E7EB]" />
              <div className="h-[220px] w-full animate-pulse rounded-xl bg-[#E5E7EB]" />
            </div>
          ))}
        </div>
      ) : charts.length === 0 ? (
        <div className="flex min-h-[420px] flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-white px-6 py-12 text-center">
          <div className="flex size-12 items-center justify-center rounded-[14px] bg-mint text-pri">
            <Plus className="size-5" aria-hidden="true" />
          </div>
          <p className="text-[16px] font-bold text-text">{t("dashboards.emptyTitle")}</p>
          <p className="max-w-[420px] text-[13px] text-mut">{t("dashboards.emptyText")}</p>
          <button
            type="button"
            className={`${primaryBtn} mt-1 inline-flex items-center gap-1.5`}
            onClick={openNew}
          >
            <Plus className="size-4" aria-hidden="true" />
            {t("dashboards.newChart")}
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {charts.map((chart) => (
            <ChartCard
              key={chart.id}
              farmId={farmId}
              chart={chart}
              todayIso={todayIso}
              lang={lang}
              metricsByCode={metricsByCode}
              blockNameById={blockNameById}
              onEdit={openEdit}
              onDelete={openDelete}
            />
          ))}
        </div>
      )}

      {todayIso !== null ? (
        <ChartDrawer
          open={drawerOpen}
          onOpenChange={setDrawerOpen}
          farmId={farmId}
          chart={editing}
          metrics={metricsQuery.data ?? []}
          blocks={blocksQuery.data ?? []}
          todayIso={todayIso}
        />
      ) : null}

      {pendingDelete !== null ? (
        <ConfirmDialog
          title={t("dashboards.deleteTitle")}
          text={t("dashboards.deleteText", { title: pendingDelete.title })}
          error={deleteError}
          cancelLabel={t("dashboards.cancel")}
          confirmLabel={t("dashboards.deleteConfirm")}
          pending={deleting}
          onCancel={() => {
            setDeleteError(null)
            setPendingDelete(null)
          }}
          onConfirm={() => void confirmDelete()}
        />
      ) : null}
    </div>
  )
}
