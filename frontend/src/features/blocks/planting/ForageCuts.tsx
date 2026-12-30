import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../../app/auth"
import { IfCanAdd } from "../../../components/IfCanAdd"
import { Modal } from "../../../components/Modal"
import { ApiError, apiGet, apiSend } from "../../../lib/api"
import { cn } from "../../../lib/utils"
import { Field, FormError, inputClass, outlineButton, primaryButton } from "../../pivots/ui"
import { DoneByField, doneByText } from "../../team/DoneByField"
import type { DoneBy } from "../../team/types"
import { farmToday, formatMediumDate } from "../../weather/format"
import { activeLang } from "../types"
import { InlineError } from "../wizard/wizardUi"
import { DateInput } from "../../../components/DateInput"

type Cut = { id: string; date: string; notes: string | null; done_by: DoneBy; version: number }

const cutsKey = (blockId: string) => ["forage-cuts", blockId] as const
const cutsPath = (blockId: string) => `/v1/blocks/${blockId}/forage-cuts`

const ERROR_KEYS: Record<string, string> = {
  "forage_cut.date_in_future": "blocks.cuts.errors.future",
  "forage_cut.not_perennial_forage": "blocks.cuts.errors.notPerennial",
  "done_by.unknown": "pivots.logs.errors.doneBy",
}

function cutErrors(error: unknown): { date?: string; general: string | null } {
  if (error instanceof ApiError) {
    if (error.status === 409 || error.status === 428) return { general: "blocks.cuts.errors.conflict" }
    if (error.status === 403) return { general: "pivots.errors.denied" }
    if (error.fields.date !== undefined) {
      return { date: ERROR_KEYS[error.fields.date] ?? "blocks.cuts.errors.date", general: null }
    }
    const code = Object.values(error.fields)[0] ?? error.code
    return { general: ERROR_KEYS[code] ?? "blocks.cuts.errors.save" }
  }
  return { general: "blocks.cuts.errors.save" }
}

function CutModal({ blockId, cut, today, onClose }: { blockId: string; cut: Cut | null; today: string; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [date, setDate] = useState(cut?.date ?? today)
  const [notes, setNotes] = useState(cut?.notes ?? "")
  const [doneBy, setDoneBy] = useState<string | null>(cut?.done_by.worker_id ?? null)
  const [errors, setErrors] = useState<{ date?: string; general: string | null }>({ general: null })
  const [busy, setBusy] = useState(false)

  async function save() {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      setErrors({ date: "blocks.cuts.errors.date", general: null })
      return
    }
    setErrors({ general: null })
    setBusy(true)
    const body = { date, notes: notes.trim() === "" ? null : notes.trim() }
    try {
      if (cut === null) {
        await apiSend<Cut>("POST", cutsPath(blockId), { ...body, done_by_worker_id: doneBy })
      } else {
        // Who did it is sent only when changed, so it stays as stored otherwise.
        const changed = doneBy !== cut.done_by.worker_id
        await apiSend<Cut>(
          "PUT",
          `${cutsPath(blockId)}/${cut.id}`,
          changed ? { ...body, done_by_worker_id: doneBy } : body,
          { "If-Match": String(cut.version) },
        )
      }
      await queryClient.invalidateQueries({ queryKey: cutsKey(blockId) })
      onClose()
    } catch (caught) {
      setErrors(cutErrors(caught))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      labelledBy="cut-title"
      title={t(cut === null ? "blocks.cuts.add" : "blocks.cuts.edit")}
      footer={
        <div className="flex flex-col gap-2">
          <FormError message={errors.general} />
          <div className="flex justify-end gap-2">
            <button type="button" className={outlineButton} onClick={onClose}>
              {t("journal.cancel")}
            </button>
            <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
              {busy ? t("pivots.saving") : t("pivots.save")}
            </button>
          </div>
        </div>
      }
    >
      <div className="flex flex-col gap-3">
        <Field label={t("blocks.cuts.date")} tag="required" error={errors.date}>
          <DateInput className={inputClass} max={today} value={date} onChange={(event) => setDate(event.target.value)} />
        </Field>
        <Field label={t("pivots.logs.notes")} tag="optional">
          <textarea className={cn(inputClass, "h-20 py-2")} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
        <DoneByField value={doneBy} onChange={setDoneBy} />
      </div>
    </Modal>
  )
}

function DeleteCutModal({ blockId, cut, onClose }: { blockId: string; cut: Cut; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function remove() {
    setBusy(true)
    setGeneral(null)
    try {
      await apiSend<void>("DELETE", `${cutsPath(blockId)}/${cut.id}`, undefined, { "If-Match": String(cut.version) })
      await queryClient.invalidateQueries({ queryKey: cutsKey(blockId) })
      onClose()
    } catch (caught) {
      setGeneral(cutErrors(caught).general)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      onClose={onClose}
      labelledBy="delete-cut-title"
      title={t("blocks.cuts.deleteTitle")}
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
      <p className="text-[13px]">{t("blocks.cuts.deleteText", { date: formatMediumDate(cut.date, lang) })}</p>
    </Modal>
  )
}

/** Cuts log of a perennial forage block (D-134). */
export function ForageCuts({ blockId }: { blockId: string }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const [editing, setEditing] = useState<{ cut: Cut | null } | null>(null)
  const [deleting, setDeleting] = useState<Cut | null>(null)
  const farmQuery = useQuery({
    queryKey: ["farm", currentFarmId],
    queryFn: () => apiGet<{ timezone: string }>(`/v1/farms/${currentFarmId}`),
    enabled: currentFarmId !== null,
  })
  const cutsQuery = useQuery({
    queryKey: cutsKey(blockId),
    queryFn: () => apiGet<{ cuts: Cut[] }>(cutsPath(blockId)),
  })
  const today = farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)
  const cuts = cutsQuery.data?.cuts ?? []
  return (
    <section className="rounded-2xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[15px] font-bold">{t("blocks.cuts.title")}</h2>
        <IfCanAdd part="growth_harvest" action="add_logs">
          <button type="button" className={outlineButton} disabled={today === null} onClick={() => setEditing({ cut: null })}>
            {t("blocks.cuts.add")}
          </button>
        </IfCanAdd>
      </div>
      {cutsQuery.isPending ? <p className="mt-3 text-[13px]">{t("common.loading")}</p> : null}
      {cutsQuery.isError ? <InlineError onRetry={() => void cutsQuery.refetch()} /> : null}
      {cutsQuery.isSuccess && cuts.length === 0 ? (
        <p className="mt-3 text-[13px] text-mut">{t("blocks.cuts.empty")}</p>
      ) : null}
      {cuts.length > 0 ? (
        <ul className="mt-2">
          {cuts.map((cut) => {
            const who = doneByText(cut.done_by, t)
            return (
              <li key={cut.id} className="border-b border-line py-2 text-[13px] last:border-b-0">
                <p className="font-semibold">{formatMediumDate(cut.date, lang)}</p>
                {cut.notes !== null ? (
                  <p className="break-words text-mut" dir="auto">
                    {cut.notes}
                  </p>
                ) : null}
                {who !== null ? <p className="text-[12px] text-mut">{t("pivots.logs.doneBy", { name: who })}</p> : null}
                <IfCanAdd part="growth_harvest" action="add_logs">
                  <div className="flex gap-4">
                    <button type="button" className="min-h-11 font-semibold text-pri" disabled={today === null} onClick={() => setEditing({ cut })}>
                      {t("blocks.edit")}
                    </button>
                    <button type="button" className="min-h-11 font-semibold text-[#B42318]" onClick={() => setDeleting(cut)}>
                      {t("pivots.logs.delete")}
                    </button>
                  </div>
                </IfCanAdd>
              </li>
            )
          })}
        </ul>
      ) : null}
      {editing !== null && today !== null ? (
        <CutModal blockId={blockId} cut={editing.cut} today={today} onClose={() => setEditing(null)} />
      ) : null}
      {deleting !== null ? <DeleteCutModal blockId={blockId} cut={deleting} onClose={() => setDeleting(null)} /> : null}
    </section>
  )
}
