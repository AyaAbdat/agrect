import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Wrench } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { apiGet, apiSend } from "../../lib/api"
import type { BlockListItem } from "../blocks/types"
import { formatMediumDate } from "../weather/format"
import { LoadError, PageSkeleton, cardClass, outlineBtn, primaryBtn } from "../weather/ui"
import { AssetItemDrawer } from "./AssetItemDrawer"
import { DeviationsCard } from "./DeviationsCard"
import {
  normalizeDeviations,
  normalizeMaintenanceItems,
  type MaintenancePlanItem,
  type MaintenancePlanResponse,
  type PlanDeviationsResponse,
} from "./types"
import { IfCanAdd } from "../../components/IfCanAdd"

function maintenancePath(farmId: string, blockId: string | null): string {
  if (blockId === null) return `/v1/farms/${farmId}/maintenance-plan`
  return `/v1/farms/${farmId}/maintenance-plan?block_id=${encodeURIComponent(blockId)}`
}

function settingsLinkFor(item: MaintenancePlanItem, selectedBlockId: string | null): string {
  const kind = item.kind.toLowerCase()
  if (
    kind === "station" ||
    kind === "fertigation_station" ||
    kind === "pump" ||
    kind === "water_source"
  ) {
    return "/station"
  }
  if (kind === "valve") {
    const targetBlock = item.block_id ?? selectedBlockId
    return targetBlock !== null ? `/blocks/${targetBlock}/soil-water/settings` : "/blocks"
  }
  if (item.equipment_id !== null && item.equipment_id !== undefined && item.equipment_id !== "") {
    return `/team/machines/${item.equipment_id}`
  }
  return "/team?tab=machines"
}

function isRowOverdue(item: MaintenancePlanItem, today: string | null): boolean {
  if (item.overdue === true) return true
  if (today === null || item.next_due === null || item.next_due.trim() === "") return false
  const isoDay = item.next_due.slice(0, 10)
  return /^\d{4}-\d{2}-\d{2}$/.test(isoDay) && isoDay < today
}

function formatDateCell(raw: string | null, lang: string): string {
  if (raw === null || raw.trim() === "") return "—"
  const isoDay = raw.slice(0, 10)
  if (/^\d{4}-\d{2}-\d{2}$/.test(isoDay)) {
    return formatMediumDate(isoDay, lang)
  }
  return raw
}

function kindLabel(kind: string, t: (key: string) => string): string {
  const key = `plans.maintenance.kinds.${kind}`
  const translated = t(key)
  return translated === key ? kind : translated
}

function workOrderStatusLabel(status: string, t: (key: string) => string): string {
  const key = `plans.maintenance.workOrderStatuses.${status}`
  const translated = t(key)
  return translated === key ? status : translated
}

async function fetchDeviations(
  farmId: string,
  blockId: string | null,
): Promise<PlanDeviationsResponse> {
  const query = blockId === null ? "" : `?block_id=${encodeURIComponent(blockId)}`
  return await apiGet<PlanDeviationsResponse>(
    `/v1/farms/${farmId}/maintenance-plan/deviations${query}`,
  )
}

export function MaintenanceTab({
  farmId,
  block,
  today,
  lang,
}: {
  farmId: string
  block: BlockListItem | null
  today: string | null
  lang: string
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const blockId = block?.id ?? null

  const maintenanceQuery = useQuery({
    queryKey: ["maintenance-plan", farmId, blockId],
    queryFn: () => apiGet<MaintenancePlanResponse>(maintenancePath(farmId, blockId)),
  })

  const deviationsQuery = useQuery({
    queryKey: ["maintenance-deviations", farmId, blockId],
    queryFn: () => fetchDeviations(farmId, blockId),
  })
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<MaintenancePlanItem | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["maintenance-plan", farmId] })
    void queryClient.invalidateQueries({ queryKey: ["maintenance-deviations", farmId] })
    void queryClient.invalidateQueries({ queryKey: ["alerts"] })
  }

  function openEditor(item: MaintenancePlanItem | null) {
    setEditing(item)
    setDrawerOpen(true)
  }

  async function markDone(item: MaintenancePlanItem) {
    setActionError(null)
    try {
      await apiSend(
        "POST",
        `/v1/farms/${farmId}/maintenance-items/${item.id}/done`,
        {},
        { "If-Match": String(item.version ?? 1) },
      )
    } catch {
      setActionError("plans.errors.conflict")
    }
    refresh()
  }

  const items = useMemo(
    () => normalizeMaintenanceItems(maintenanceQuery.data),
    [maintenanceQuery.data],
  )
  const deviations = useMemo(
    () => normalizeDeviations(deviationsQuery.data),
    [deviationsQuery.data],
  )

  if (maintenanceQuery.isPending) return <PageSkeleton />

  if (maintenanceQuery.isError) {
    return (
      <LoadError
        onRetry={() =>
          void queryClient.invalidateQueries({
            queryKey: ["maintenance-plan", farmId, blockId],
          })
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <section className={cardClass}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-bold">{t("plans.maintenance.title")}</h2>
            <p className="mt-0.5 text-[13px] text-mut">{t("plans.maintenance.sub")}</p>
          </div>
          <IfCanAdd part="pivots_gensets" action="add_logs">
            <button type="button" className={primaryBtn} onClick={() => openEditor(null)}>
              {t("plans.maintenance.item.add")}
            </button>
          </IfCanAdd>
        </div>
        {actionError !== null ? (
          <p className="mb-3 text-[12px] text-red">{t(actionError)}</p>
        ) : null}

        {items.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-6 py-14 text-center">
            <div className="flex size-12 items-center justify-center rounded-[14px] bg-mint text-pri">
              <Wrench className="size-5" aria-hidden="true" />
            </div>
            <p className="text-[16px] font-bold">{t("plans.maintenance.emptyTitle")}</p>
            <p className="max-w-[460px] text-[13px] text-mut">
              {t("plans.maintenance.emptyText")}
            </p>
            <div className="mt-1 flex flex-wrap justify-center gap-2">
              <Link to="/station" className={`inline-flex items-center ${outlineBtn}`}>
                {t("plans.maintenance.openStation")}
              </Link>
              <Link to="/team?tab=machines" className={`inline-flex items-center ${outlineBtn}`}>
                {t("plans.maintenance.openMachines")}
              </Link>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-start text-[13px]">
              <thead className="text-[12px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.maintenance.colEquipment")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.maintenance.colInterval")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.maintenance.colLastDone")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.maintenance.colNextDue")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.maintenance.colOwner")}
                  </th>
                  <th className="py-2 text-start font-semibold">
                    {t("plans.maintenance.colWorkOrder")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, index) => {
                  const overdue = isRowOverdue(item, today)
                  const hasInterval =
                    item.interval !== null && item.interval.trim() !== ""
                  return (
                    <tr
                      key={item.id ?? `${item.kind}-${item.equipment}-${index}`}
                      className={`border-b border-line last:border-b-0 ${
                        overdue ? "bg-[#FEF2F2]/70" : ""
                      }`}
                    >
                      <td className="py-3 pe-3 align-top">
                        <p className="font-semibold text-text">{item.equipment}</p>
                        <p className="text-[12px] text-mut">
                          {kindLabel(item.kind, t)}
                          {item.task !== undefined && item.task !== "" ? ` · ${item.task}` : ""}
                        </p>
                        {item.editable === true ? (
                          <button
                            type="button"
                            className="mt-1 text-[12px] font-semibold text-pri hover:underline"
                            onClick={() => openEditor(item)}
                          >
                            {t("plans.maintenance.item.edit")}
                          </button>
                        ) : null}
                      </td>
                      <td className="py-3 pe-3 align-top">
                        {hasInterval ? (
                          <span dir="ltr">{item.interval}</span>
                        ) : item.editable === true ? (
                          <button
                            type="button"
                            className="font-semibold text-pri hover:underline"
                            onClick={() => openEditor(item)}
                          >
                            {t("plans.maintenance.addInterval")}
                          </button>
                        ) : (
                          <Link
                            to={settingsLinkFor(item, blockId)}
                            className="font-semibold text-pri hover:underline"
                          >
                            {t("plans.maintenance.addInterval")}
                          </Link>
                        )}
                      </td>
                      <td className="py-3 pe-3 align-top text-mut">
                        {formatDateCell(item.last_done, lang)}
                      </td>
                      <td className="py-3 pe-3 align-top">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className={overdue ? "font-semibold text-red" : "text-text"}>
                            {formatDateCell(item.next_due, lang)}
                          </span>
                          {overdue ? (
                            <span className="shrink-0 rounded-full bg-[#FEE2E2] px-2 py-0.5 text-[12px] font-semibold text-red">
                              {t("plans.maintenance.overdue")}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="py-3 pe-3 align-top text-mut">
                        {item.owner !== null && item.owner.trim() !== "" ? item.owner : "—"}
                      </td>
                      <td className="py-3 align-top">
                        {item.work_order !== null ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="inline-flex rounded-full border border-line bg-[#F9FAFB] px-2 py-0.5 text-[12px] font-semibold text-text">
                              {workOrderStatusLabel(item.work_order.status, t)}
                            </span>
                            {item.editable === true ? (
                              <button
                                type="button"
                                className="text-[12px] font-semibold text-pri hover:underline"
                                onClick={() => void markDone(item)}
                              >
                                {t("plans.maintenance.item.markDone")}
                              </button>
                            ) : null}
                          </div>
                        ) : (
                          <span className="text-mut">—</span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <DeviationsCard
        deviations={deviations}
        loading={deviationsQuery.isPending}
        error={deviationsQuery.isError}
        onRetry={() =>
          void queryClient.invalidateQueries({
            queryKey: ["maintenance-deviations", farmId, blockId],
          })
        }
        lang={lang}
      />

      <AssetItemDrawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        farmId={farmId}
        blockId={blockId}
        item={editing}
        onSaved={refresh}
      />
    </div>
  )
}
