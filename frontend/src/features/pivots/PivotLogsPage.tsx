import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { IfCanAdd } from "../../components/IfCanAdd"
import { Modal } from "../../components/Modal"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { canAdd, canSee } from "../../lib/access"
import { crumbClass } from "../../lib/navStyles"
import { UNIT_G_L, UNIT_HOURS, UNIT_L, UNIT_MM, UNIT_PERCENT } from "../../lib/units"
import { cn } from "../../lib/utils"
import type { BlockDetail } from "../blocks/types"
import { activeLang } from "../blocks/types"
import { formatMediumDate } from "../weather/format"
import { doneByText } from "../team/DoneByField"
import { errorMessages, pivotKey, pivotPath, usePivot, usePivotLogs } from "./api"
import { PivotLogSheet } from "./PivotLogSheet"
import type { Pivot, PivotLog } from "./types"
import { FormError, Tag, cardClass, outlineButton, primaryButton, useHourMeter, useNumber } from "./ui"
import { ExportButton } from "../exports/ExportButton"

/** One log: date, kind, run, water, products and who did it. */
export function LogCard({
  log,
  onEdit,
  onDelete,
}: {
  log: PivotLog
  onEdit?: () => void
  onDelete?: () => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const who = doneByText(log.done_by, t)
  return (
    <article className="rounded-xl border border-line bg-white p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[13px] font-bold">
          <bdi>{formatMediumDate(log.date, lang)}</bdi>
          {log.start_time !== null ? (
            <>
              {" · "}
              <bdi dir="ltr">{log.start_time}</bdi>
            </>
          ) : null}
          {" · "}
          {t(`pivots.logs.kind.${log.kind}`)}
        </p>
        <Tag kind={log.hours_label} />
      </div>
      <p className="mt-1 text-[13px]" dir="auto">
        {[
          `${log.speed_pct} ${UNIT_PERCENT}`,
          t(`pivots.direction.${log.direction}`),
          log.hours !== null ? `${num(log.hours, 1)} ${UNIT_HOURS}` : null,
          log.circles !== null ? t("pivots.logs.circlesCount", { count: num(log.circles, 2) }) : null,
          log.mm_applied !== null ? `${num(log.mm_applied, 1)} ${UNIT_MM}` : t("pivots.logs.mmUnknown"),
        ]
          .filter((part) => part !== null)
          .join(" · ")}
      </p>
      {log.kind === "fertigation" ? (
        <ul className="mt-1 text-[12px] text-mut">
          {log.tank_fill_l !== null ? <li>{t("pivots.logs.tankFill", { value: num(log.tank_fill_l, 0), unit: UNIT_L })}</li> : null}
          {log.products.map((row) => (
            <li key={row.product_id} dir="auto">
              {row.product_name} · {num(row.quantity, 2)} {row.unit === "kg" ? "kg" : UNIT_L}
              {row.concentration_g_l !== null ? ` · ${num(row.concentration_g_l, 1)} ${UNIT_G_L}` : ""}
            </li>
          ))}
        </ul>
      ) : null}
      {log.notes !== null ? (
        <p className="mt-1 text-[12px] text-mut" dir="auto">
          {log.notes}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
        <p className="text-[12px] text-mut">{who !== null ? t("pivots.logs.doneBy", { name: who }) : null}</p>
        {onEdit !== undefined || onDelete !== undefined ? (
          <div className="flex gap-2">
            {onEdit !== undefined ? (
              <button type="button" className={outlineButton} onClick={onEdit}>
                {t("pivots.logs.edit")}
              </button>
            ) : null}
            {onDelete !== undefined ? (
              <button type="button" className={cn(outlineButton, "text-[#B42318]")} onClick={onDelete}>
                {t("pivots.logs.delete")}
              </button>
            ) : null}
          </div>
        ) : null}
      </div>
    </article>
  )
}

function DeleteLogModal({ blockId, log, onClose }: { blockId: string; log: PivotLog; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [general, setGeneral] = useState<string | null>(null)
  async function remove() {
    setBusy(true)
    setGeneral(null)
    try {
      await apiSend<void>("DELETE", `${pivotPath(blockId)}/logs/${log.id}`, undefined, { "If-Match": String(log.version) })
      await queryClient.invalidateQueries({ queryKey: pivotKey(blockId) })
      onClose()
    } catch (caught) {
      setGeneral(errorMessages(caught).general ?? "pivots.errors.save")
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      onClose={onClose}
      labelledBy="delete-log-title"
      title={t("pivots.logs.deleteTitle")}
      sub={t(log.kind === "fertigation" ? "pivots.logs.deleteTextFertigation" : "pivots.logs.deleteText")}
      footer={
        <div className="flex flex-col gap-2">
          <FormError message={general} />
          <div className="flex justify-end gap-2">
            <button type="button" className={outlineButton} onClick={onClose}>
              {t("journal.cancel")}
            </button>
            <button type="button" className={cn(primaryButton, "bg-[#B42318]")} disabled={busy} onClick={() => void remove()}>
              {t("pivots.logs.delete")}
            </button>
          </div>
        </div>
      }
    >
      <p className="text-[13px]">{t("pivots.logs.deleteMeter")}</p>
    </Modal>
  )
}

function LogsBody({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t } = useTranslation()
  const { access } = useAuth()
  const hourMeter = useHourMeter()
  const logsQuery = usePivotLogs(blockId)
  const [sheet, setSheet] = useState<{ log: PivotLog | null } | null>(null)
  const [deleting, setDeleting] = useState<PivotLog | null>(null)
  const editable = canAdd(access, "pivots_gensets", "add_logs")

  let list
  if (logsQuery.isPending) {
    list = <div className="h-40 animate-pulse rounded-2xl bg-[#E5E7EB]" />
  } else if (logsQuery.isError) {
    list = (
      <section className={cn(cardClass, "text-center")}>
        <p className="text-[13px]">{t("common.loadError")}</p>
        <button type="button" className={cn(primaryButton, "mt-3")} onClick={() => void logsQuery.refetch()}>
          {t("common.retry")}
        </button>
      </section>
    )
  } else if (logsQuery.data.logs.length === 0) {
    list = (
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("pivots.logs.emptyTitle")}</h2>
        <p className="mt-1 text-[13px] text-mut">{t("pivots.logs.emptyText")}</p>
      </section>
    )
  } else {
    list = (
      <div className="grid gap-3 lg:grid-cols-2">
        {logsQuery.data.logs.map((log) => (
          <LogCard
            key={log.id}
            log={log}
            onEdit={editable ? () => setSheet({ log }) : undefined}
            onDelete={editable ? () => setDeleting(log) : undefined}
          />
        ))}
      </div>
    )
  }

  return (
    <>
      <section className={cn(cardClass, "flex flex-wrap items-center justify-between gap-3")}>
        <div>
          <p className="text-[12px] text-mut">{t("pivots.hourMeter.title")}</p>
          <p className="text-[22px] font-bold" dir="auto">
            {hourMeter(logsQuery.data?.hour_meter_h ?? pivot.hour_meter_h)}
          </p>
          <p className="text-[12px] text-mut">{t("pivots.logs.meterNote")}</p>
        </div>
        <IfCanAdd part="pivots_gensets" action="add_logs">
          <button type="button" className={primaryButton} onClick={() => setSheet({ log: null })}>
            {t("pivots.logs.add")}
          </button>
        </IfCanAdd>
      </section>
      {list}
      {sheet !== null ? (
        <PivotLogSheet blockId={blockId} pivot={pivot} log={sheet.log} open onClose={() => setSheet(null)} />
      ) : null}
      {deleting !== null ? <DeleteLogModal blockId={blockId} log={deleting} onClose={() => setDeleting(null)} /> : null}
    </>
  )
}

/** Pivot logs (D-128): irrigation and fertigation runs of one pivot block. */
export function PivotLogsPage() {
  const { t } = useTranslation()
  const { blockId } = useParams()
  const { access } = useAuth()
  const sees = canSee(access, "pivots_gensets")
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined && sees,
  })
  const pivotQuery = usePivot(blockId, sees)
  if (blockId === undefined) return null

  let body
  if (!sees) {
    body = <p className={`${cardClass} text-[13px]`}>{t("pivots.overview.noPart")}</p>
  } else if (pivotQuery.isPending) {
    body = <div className="h-40 animate-pulse rounded-2xl bg-[#E5E7EB]" />
  } else if (pivotQuery.isError) {
    const notPivot = pivotQuery.error instanceof ApiError && pivotQuery.error.status === 422
    body = notPivot ? (
      <p className={cn(cardClass, "text-[13px]")}>{t("pivots.errors.notAPivot")}</p>
    ) : (
      <section className={cn(cardClass, "text-center")}>
        <p className="text-[13px]">{t("common.loadError")}</p>
        <button type="button" className={cn(primaryButton, "mt-3")} onClick={() => void pivotQuery.refetch()}>
          {t("common.retry")}
        </button>
      </section>
    )
  } else if (pivotQuery.data === null) {
    body = (
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("pivots.overview.emptyTitle")}</h2>
        <p className="mt-1 text-[13px] text-mut">{t("pivots.logs.needsSettings")}</p>
        <IfCanAdd part="pivots_gensets">
          <Link to={`/blocks/${blockId}/pivot-setup?step=2`} className={cn(primaryButton, "mt-3")}>
            {t("pivots.overview.setUp")}
          </Link>
        </IfCanAdd>
      </section>
    )
  } else {
    body = <LogsBody blockId={blockId} pivot={pivotQuery.data} />
  }

  return (
    <div className="flex flex-col gap-4 lg:gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={crumbClass}>{blockQuery.data !== undefined ? t("pivots.overview.crumb", { name: blockQuery.data.name }) : t("nav.blocks")}</p>
          <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{t("nav.pivotLogs")}</h1>
        </div>
        <ExportButton template="irrigation_log" blockId={blockId} />
      </header>
      {body}
    </div>
  )
}
