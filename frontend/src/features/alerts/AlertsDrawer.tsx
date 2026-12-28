import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { Badge } from "@/components/ui/badge"
import { Drawer } from "../../components/Drawer"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import { ChoiceChip, LoadError, SourceTag, outlineBtn } from "../weather/ui"
import { alertLink, formatAlertMessage, formatDateTime } from "./format"
import { SEVERITY_ORDER, type AlertItem, type AlertList, type AlertSeverity } from "./types"

type FarmBrief = {
  id: string
  timezone: string
}

const SEVERITY_BADGE: Record<AlertSeverity, string> = {
  critical: "bg-[#FEE2E2] text-red",
  warning: "bg-[#FEF3C7] text-amb",
  info: "bg-mint text-pri",
}

const SEVERITY_BORDER: Record<AlertSeverity, string> = {
  critical: "border-[#FECACA]",
  warning: "border-[#FDE68A]",
  info: "border-line",
}

export function AlertsDrawer({
  open,
  onOpenChange,
  farmId,
  blocks,
  selectedBlock,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string | null
  blocks: BlockListItem[]
  selectedBlock: BlockListItem | null
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()
  const [scope, setScope] = useState<"all" | "block">("all")
  const [ackingId, setAckingId] = useState<string | null>(null)
  const [bannerError, setBannerError] = useState<string | null>(null)

  useEffect(() => {
    if (selectedBlock === null) setScope("all")
  }, [selectedBlock])

  useEffect(() => {
    if (open) setBannerError(null)
  }, [open])

  const effectiveBlockId = scope === "block" && selectedBlock !== null ? selectedBlock.id : null

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmBrief>(`/v1/farms/${farmId}`),
    enabled: open && farmId !== null,
  })
  const timeZone = farmQuery.data?.timezone ?? "UTC"

  const alertsQuery = useQuery({
    queryKey: ["alerts", farmId, "list", effectiveBlockId ?? "all"],
    queryFn: () => {
      const qs =
        effectiveBlockId === null
          ? ""
          : `?block_id=${encodeURIComponent(effectiveBlockId)}`
      return apiGet<AlertList>(`/v1/farms/${farmId}/alerts${qs}`)
    },
    enabled: open && farmId !== null,
  })

  const blockNames = useMemo(
    () => new Map(blocks.map((block) => [block.id, block.name])),
    [blocks],
  )

  const grouped = useMemo(() => {
    const items = alertsQuery.data?.alerts ?? []
    const groups: { severity: AlertSeverity; items: AlertItem[] }[] = []
    for (const severity of SEVERITY_ORDER) {
      const matching = items
        .filter((item) => item.severity === severity)
        .sort((a, b) => new Date(b.last_seen).getTime() - new Date(a.last_seen).getTime())
      if (matching.length > 0) {
        groups.push({ severity, items: matching })
      }
    }
    return groups
  }, [alertsQuery.data])

  async function refreshAlerts() {
    if (farmId === null) return
    await queryClient.invalidateQueries({ queryKey: ["alerts", farmId] })
  }

  async function acknowledge(alert: AlertItem) {
    if (farmId === null) return
    setAckingId(alert.id)
    setBannerError(null)
    try {
      await apiSend<AlertItem>(
        "POST",
        `/v1/farms/${farmId}/alerts/${alert.id}/acknowledge`,
        undefined,
        { "If-Match": String(alert.version) },
      )
      await refreshAlerts()
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 412) {
          setBannerError("alerts.errors.conflict")
          await refreshAlerts()
        } else if (error.status === 409) {
          if (error.code === "conflict.version") {
            setBannerError("alerts.errors.conflict")
          }
          await refreshAlerts()
        } else {
          setBannerError("alerts.errors.acknowledge")
        }
      } else {
        setBannerError("alerts.errors.acknowledge")
      }
    } finally {
      setAckingId(null)
    }
  }

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("alerts.drawerCrumb")}
      title={t("alerts.drawerTitle")}
    >
      <div className="flex flex-col gap-4">
        <Link
          to="/alerts"
          onClick={() => onOpenChange(false)}
          className="self-start text-[12px] font-semibold text-pri hover:underline"
        >
          {t("alertsPage.openAll")}
        </Link>
        {selectedBlock !== null ? (
          <div className="flex flex-wrap items-center gap-2">
            <ChoiceChip selected={scope === "all"} onClick={() => setScope("all")}>
              {t("alerts.filterAll")}
            </ChoiceChip>
            <ChoiceChip selected={scope === "block"} onClick={() => setScope("block")}>
              {t("alerts.filterThisBlock")}
            </ChoiceChip>
          </div>
        ) : null}

        {bannerError !== null ? (
          <div
            role="alert"
            className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
          >
            {t(bannerError)}
          </div>
        ) : null}

        {alertsQuery.isLoading ? (
          <div className="flex flex-col gap-3">
            <div className="h-20 animate-pulse rounded-2xl bg-[#E5E7EB]" />
            <div className="h-20 animate-pulse rounded-2xl bg-[#E5E7EB]" />
            <div className="h-20 animate-pulse rounded-2xl bg-[#E5E7EB]" />
          </div>
        ) : alertsQuery.isError ? (
          <LoadError onRetry={() => void alertsQuery.refetch()} />
        ) : grouped.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-line bg-[#F9FAFB] px-6 py-14 text-center">
            <p className="text-[14px] font-semibold text-text">{t("alerts.empty")}</p>
          </div>
        ) : (
          <div className="flex flex-col gap-5">
            {grouped.map((group) => (
              <section key={group.severity} className="flex flex-col gap-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${SEVERITY_BADGE[group.severity]}`}
                  >
                    {t(`alerts.severity.${group.severity}`)}
                  </span>
                </div>
                <div className="flex flex-col gap-2.5">
                  {group.items.map((alert) => {
                    const blockName =
                      alert.block_id !== null ? blockNames.get(alert.block_id) : undefined
                    return (
                      <article
                        key={alert.id}
                        className={`flex flex-col gap-2.5 rounded-2xl border bg-white p-3.5 ${SEVERITY_BORDER[alert.severity]}`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="min-w-0 flex-1 text-[13px] font-medium leading-snug text-text">
                            {formatAlertMessage(alert, t, lang, timeZone)}
                          </p>
                          <SourceTag kind={alert.source} />
                        </div>

                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-mut">
                          {alert.block_id !== null && blockName !== undefined ? (
                            <Link
                              to={`/blocks/${alert.block_id}/overview`}
                              onClick={() => onOpenChange(false)}
                              className="font-semibold text-pri underline-offset-2 hover:underline"
                            >
                              {blockName}
                            </Link>
                          ) : null}
                          {alertLink(alert.params) !== null ? (
                            <Link
                              to={alertLink(alert.params) ?? "/"}
                              onClick={() => onOpenChange(false)}
                              className="font-semibold text-pri underline-offset-2 hover:underline"
                            >
                              {t("alerts.openGenset")}
                            </Link>
                          ) : null}
                          <span>
                            {t("alerts.firstSeen", {
                              time: formatDateTime(alert.first_seen, timeZone, lang),
                            })}
                          </span>
                        </div>

                        <div className="flex items-center justify-end gap-2">
                          {alert.state === "open" ? (
                            <button
                              type="button"
                              className={`${outlineBtn} h-8 px-3 text-[12px]`}
                              disabled={ackingId === alert.id}
                              onClick={() => void acknowledge(alert)}
                            >
                              {ackingId === alert.id
                                ? t("alerts.acknowledging")
                                : t("alerts.acknowledge")}
                            </button>
                          ) : (
                            <Badge variant="secondary" className="bg-[#E5E7EB] text-mut">
                              {t("alerts.acknowledged")}
                            </Badge>
                          )}
                        </div>
                      </article>
                    )
                  })}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </Drawer>
  )
}
