import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useCallback, useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { useLocation } from "react-router"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { activeLang } from "../blocks/types"
import { formatEventDate } from "../soilwater/display"
import type { FarmClock } from "../soilwater/types"
import { ConfirmDialog } from "../station/dialog"
import { formatHour } from "../weather/format"
import { LoadError, cardClass, outlineBtn } from "../weather/ui"
import type { ExportLinkRow } from "./types"

const FIRST_ROWS = 10
const STATUS_STYLE: Record<ExportLinkRow["status"], string> = {
  active: "bg-mint text-pri",
  expired: "bg-[#E5E7EB] text-mut",
  revoked: "bg-[#E5E7EB] text-mut",
}

function LinksList({ farmId, onReady }: { farmId: string; onReady: () => void }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()
  const key = ["export-links", farmId]
  const query = useQuery({
    queryKey: key,
    queryFn: () => apiGet<{ links: ExportLinkRow[] }>(`/v1/farms/${farmId}/exports/links`),
  })
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
  })
  const [asked, setAsked] = useState<ExportLinkRow | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const ready = query.isSuccess && farmQuery.isSuccess
  useEffect(() => {
    if (ready) onReady()
  }, [ready, onReady])

  if (query.isError || farmQuery.isError) {
    return (
      <LoadError
        onRetry={() => {
          void query.refetch()
          void farmQuery.refetch()
        }}
      />
    )
  }
  if (query.data === undefined || farmQuery.data === undefined) {
    return <div className="mt-3 h-24 animate-pulse rounded-xl bg-[#E5E7EB]" />
  }
  const zone = farmQuery.data.timezone
  const moment = (iso: string) => `${formatEventDate(iso, zone, lang)}, ${formatHour(iso, zone)}`
  const links = query.data.links
  const shown = all ? links : links.slice(0, FIRST_ROWS)

  async function revoke() {
    if (asked === null) return
    setPending(true)
    setError(null)
    try {
      await apiSend("DELETE", `/v1/farms/${farmId}/exports/links/${asked.id}`, undefined, {
        "If-Match": String(asked.version),
      })
      setAsked(null)
    } catch (caught) {
      // Revoked meanwhile on another device: the refreshed list shows it.
      if (caught instanceof ApiError && (caught.status === 409 || caught.status === 404)) setAsked(null)
      else setError("exports.links.error")
    }
    await queryClient.invalidateQueries({ queryKey: key })
    setPending(false)
  }

  if (links.length === 0) {
    return <p className="mt-3 text-[13px] text-mut">{t("exports.links.empty")}</p>
  }
  return (
    <>
      <ul className="mt-2 flex flex-col">
        {shown.map((row) => (
          <li
            key={row.id}
            className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-line py-3 first:border-t-0"
          >
            <div className="min-w-0 flex-1 basis-60 text-[13px]">
              <p className="font-semibold break-all">
                <bdi>{row.file_name}</bdi>
              </p>
              <p className="mt-0.5 text-[12px] text-mut">
                {t("exports.links.made", { name: row.created_by_name, date: moment(row.created_at) })}
              </p>
              <p className="text-[12px] text-mut">
                {row.status === "revoked" && row.revoked_at !== null
                  ? t("exports.links.revokedOn", { date: moment(row.revoked_at) })
                  : t(row.status === "active" ? "exports.links.until" : "exports.links.ended", {
                      date: moment(row.expires_at),
                    })}
                {" · "}
                {t(row.include_amounts ? "exports.links.withAmounts" : "exports.links.noAmounts")}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS_STYLE[row.status]}`}>
                {t(`exports.links.status.${row.status}`)}
              </span>
              {row.status === "active" ? (
                <button
                  type="button"
                  className={outlineBtn}
                  onClick={() => {
                    setError(null)
                    setAsked(row)
                  }}
                >
                  {t("exports.links.revoke")}
                </button>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
      {links.length > shown.length ? (
        <button
          type="button"
          className="mt-1 min-h-11 text-[13px] font-semibold text-pri"
          onClick={() => setAll(true)}
        >
          {t("exports.links.showAll", { total: links.length })}
        </button>
      ) : null}
      {asked !== null ? (
        <ConfirmDialog
          title={t("exports.links.confirmTitle")}
          text={t("exports.links.confirmText", { file: asked.file_name })}
          error={error === null ? null : t(error)}
          cancelLabel={t("journal.cancel")}
          confirmLabel={t("exports.links.revoke")}
          pending={pending}
          onCancel={() => setAsked(null)}
          onConfirm={() => void revoke()}
        />
      ) : null}
    </>
  )
}

/** Settings › Farm details, owner only: who shared which export by link, and stopping a link (D-138). */
export function ExportLinksCard() {
  const { t } = useTranslation()
  const { currentFarmId, access } = useAuth()
  const { hash } = useLocation()
  const card = useRef<HTMLElement>(null)
  // Once the list is there: the cards above it have their height by then.
  const show = useCallback(() => {
    if (hash === "#export-links") card.current?.scrollIntoView({ block: "start" })
  }, [hash])
  if (currentFarmId === null || access.kind !== "owner") return null
  return (
    <section ref={card} id="export-links" className={cardClass}>
      <h2 className="text-[16px] font-bold">{t("exports.links.title")}</h2>
      <p className="mt-1 text-[13px] text-mut">{t("exports.links.sub")}</p>
      <LinksList key={currentFarmId} farmId={currentFarmId} onReady={show} />
    </section>
  )
}
