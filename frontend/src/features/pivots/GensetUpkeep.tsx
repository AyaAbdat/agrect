import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Modal } from "../../components/Modal"
import { apiGet, apiSend } from "../../lib/api"
import { UNIT_HOURS, UNIT_L } from "../../lib/units"
import { cn } from "../../lib/utils"
import { activeLang } from "../blocks/types"
import { decimalKind } from "../blocks/wizard/numbers"
import { DoneByField, doneByText } from "../team/DoneByField"
import { farmToday, formatMediumDate } from "../weather/format"
import { IfCanAdd } from "../../components/IfCanAdd"
import { errorMessages, upkeepKey, useUpkeep } from "./api"
import type { UpkeepEntry, UpkeepKind } from "./types"
import { Field, FormError, inputClass, optionalPositive, outlineButton, primaryButton, useNumber } from "./ui"
import { DateInput } from "../../components/DateInput"

export const UPKEEP_KINDS: UpkeepKind[] = ["refuel", "oil_change", "parts", "repair"]

/** Refuel, oil change, parts or repair on a genset (machine upkeep log, D-128); done by kept. */
export function UpkeepModal({
  machineId,
  kind,
  hasEngine = true,
  onClose,
}: {
  machineId: string
  kind: UpkeepKind
  hasEngine?: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const farmQuery = useQuery({
    queryKey: ["farm", currentFarmId],
    queryFn: () => apiGet<{ timezone: string }>(`/v1/farms/${currentFarmId}`),
    enabled: currentFarmId !== null,
  })
  const today = farmQuery.data !== undefined ? farmToday(farmQuery.data.timezone) : new Date().toISOString().slice(0, 10)
  const [date, setDate] = useState(today)
  const [fuel, setFuel] = useState("")
  const [hours, setHours] = useState("")
  const [parts, setParts] = useState("")
  const [notes, setNotes] = useState("")
  const [doneBy, setDoneBy] = useState<string | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function save() {
    const next: Record<string, string> = {}
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) next.date = "pivots.logs.errors.date"
    if (kind === "refuel" && decimalKind(fuel) !== "ok") next.fuel_l = "pivots.upkeep.errors.fuelRequired"
    const engine = optionalPositive(hours, true)
    if (engine.error !== null) next.engine_hours = engine.error
    setErrors(next)
    setGeneral(null)
    if (Object.keys(next).length > 0) return
    setBusy(true)
    try {
      await apiSend<UpkeepEntry>("POST", `/v1/machines/${machineId}/upkeep`, {
        kind,
        date,
        fuel_l: kind === "refuel" ? fuel.trim().replace(",", ".") : null,
        engine_hours: engine.wire,
        parts: kind === "parts" && parts.trim() !== "" ? parts.trim() : null,
        notes: notes.trim() === "" ? null : notes.trim(),
        done_by_worker_id: doneBy,
      })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: upkeepKey(machineId) }),
        queryClient.invalidateQueries({ queryKey: ["machine", machineId] }),
      ])
      onClose()
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      labelledBy="upkeep-title"
      title={t(`pivots.upkeep.kind.${kind}`)}
      sub={t("pivots.upkeep.sub")}
      footer={
        <div className="flex flex-col gap-2">
          <FormError message={general} />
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
        <Field label={t("pivots.logs.date")} error={errors.date}>
          <DateInput className={inputClass} value={date} onChange={(event) => setDate(event.target.value)} />
        </Field>
        {kind === "refuel" ? (
          <Field label={t("pivots.upkeep.fuel")} unit={UNIT_L} tag="required" error={errors.fuel_l}>
            <input className={inputClass} inputMode="decimal" value={fuel} onChange={(event) => setFuel(event.target.value)} />
          </Field>
        ) : null}
        {hasEngine ? (
          <Field label={t("pivots.upkeep.engineHours")} unit={UNIT_HOURS} tag="optional" error={errors.engine_hours}>
            <input className={inputClass} inputMode="decimal" value={hours} onChange={(event) => setHours(event.target.value)} />
          </Field>
        ) : null}
        {kind === "parts" ? (
          <Field label={t("pivots.upkeep.parts")} tag="optional" error={errors.parts}>
            <input className={inputClass} maxLength={2000} value={parts} onChange={(event) => setParts(event.target.value)} />
          </Field>
        ) : null}
        <Field label={t("pivots.logs.notes")} tag="optional" error={errors.notes}>
          <textarea className={cn(inputClass, "h-20 py-2")} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
        <DoneByField value={doneBy} onChange={setDoneBy} />
      </div>
    </Modal>
  )
}

/** One line of the upkeep log: date, what was done, litres or parts, who did it. */
export function UpkeepLine({ entry }: { entry: UpkeepEntry }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const who = doneByText(entry.done_by, t)
  const detail = [
    entry.fuel_l !== null ? `${num(entry.fuel_l, 1)} ${UNIT_L}` : null,
    entry.engine_hours !== null ? `${num(entry.engine_hours, 0)} ${UNIT_HOURS}` : null,
    entry.parts,
    entry.notes,
  ]
    .filter((part) => part !== null && part !== "")
    .join(" · ")
  return (
    <li className="border-b border-line py-2 text-[13px] last:border-b-0">
      <p className="font-semibold">
        {formatMediumDate(entry.date, lang)} · {t(`pivots.upkeep.kind.${entry.kind}`)}
      </p>
      {detail !== "" ? (
        <p className="text-mut" dir="auto">
          {detail}
        </p>
      ) : null}
      {who !== null ? <p className="text-[12px] text-mut">{t("pivots.logs.doneBy", { name: who })}</p> : null}
    </li>
  )
}

/** The machine's upkeep log with the four actions (machine page; genset alerts link here). */
/** Implements have no engine: only parts and repairs, no fuel or engine hours (D-129). */
export function UpkeepSection({ machineId, hasEngine = true }: { machineId: string; hasEngine?: boolean }) {
  const { t } = useTranslation()
  const upkeepQuery = useUpkeep(machineId)
  const [kind, setKind] = useState<UpkeepKind | null>(null)
  return (
    <section id="upkeep" className="rounded-2xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[15px] font-bold">{t("pivots.upkeep.title")}</h2>
        <IfCanAdd part="pivots_gensets" action="add_logs">
          <div className="flex flex-wrap gap-2">
            {UPKEEP_KINDS.filter((item) => hasEngine || item === "parts" || item === "repair").map((item) => (
              <button key={item} type="button" className={outlineButton} onClick={() => setKind(item)}>
                {t(`pivots.upkeep.action.${item}`)}
              </button>
            ))}
          </div>
        </IfCanAdd>
      </div>
      {upkeepQuery.isPending ? <div className="mt-3 h-16 animate-pulse rounded-xl bg-[#E5E7EB]" /> : null}
      {upkeepQuery.isError ? (
        <div className="mt-3 text-[13px]">
          <p>{t("common.loadError")}</p>
          <button type="button" className="min-h-11 text-pri underline" onClick={() => void upkeepQuery.refetch()}>
            {t("common.retry")}
          </button>
        </div>
      ) : null}
      {upkeepQuery.isSuccess && upkeepQuery.data.entries.length === 0 ? (
        <p className="mt-3 rounded-xl border border-dashed border-line px-3 py-4 text-[13px] text-mut">{t("pivots.upkeep.empty")}</p>
      ) : null}
      {upkeepQuery.isSuccess && upkeepQuery.data.entries.length > 0 ? (
        <ul className="mt-2">
          {upkeepQuery.data.entries.map((entry) => (
            <UpkeepLine key={entry.id} entry={entry} />
          ))}
        </ul>
      ) : null}
      {kind !== null ? <UpkeepModal machineId={machineId} kind={kind} hasEngine={hasEngine} onClose={() => setKind(null)} /> : null}
    </section>
  )
}
