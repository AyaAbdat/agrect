import { useQueryClient } from "@tanstack/react-query"
import { Plus, Trash2 } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Modal } from "../../components/Modal"
import { apiGet, apiSend } from "../../lib/api"
import { UNIT_HOURS, UNIT_PERCENT } from "../../lib/units"
import { cn } from "../../lib/utils"
import { showDecimal } from "../blocks/display"
import { decimalKind, integerKind } from "../blocks/wizard/numbers"
import { calibrationKey, errorMessages, historyKey, pivotKey, pivotPath } from "./api"
import type { Calibration, CalibrationRow, Pivot, SpeedLabel } from "./types"

/** Taps of at least 44 px (12 Dec design). */
export const TAP = "min-h-11"
export const inputClass =
  "h-11 w-full min-w-0 rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[16px] outline-none focus:ring-2 focus:ring-mint sm:text-[13px]"
export const primaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-full bg-pri px-4 text-[13px] font-semibold text-white disabled:opacity-60"
export const outlineButton =
  "inline-flex min-h-11 items-center justify-center rounded-full border border-line bg-white px-4 text-[13px] font-semibold disabled:opacity-60"
export const cardClass = "rounded-2xl border border-line bg-white p-4"

export function useNumber() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? i18n.language
  return (value: string | number | null | undefined, places: number) =>
    showDecimal(value, places, lang, t("common.missing"))
}

/** The one hour meter format (overview, settings, history): whole hours with the unit. */
export function useHourMeter() {
  const num = useNumber()
  return (value: string | number | null | undefined) =>
    value === null || value === undefined ? num(null, 0) : `${num(value, 0)} ${UNIT_HOURS}`
}

type TagKind = SpeedLabel | "entered" | "calculated"

const TAG_STYLE: Record<TagKind, string> = {
  calibrated: "bg-mint text-pri",
  calculated: "bg-mint text-pri",
  estimated: "bg-[#FEF3C7] text-amb",
  not_enough_data: "bg-[#E5E7EB] text-mut",
  entered: "bg-[#E5E7EB] text-mut",
}

/** The source label the API gives a number, shown as it is (calibrated, estimated...). */
export function Tag({ kind }: { kind: TagKind }) {
  const { t } = useTranslation()
  return (
    <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[12px] font-semibold", TAG_STYLE[kind])}>
      {t(`pivots.tags.${kind}`)}
    </span>
  )
}

export function FormError({ message }: { message: string | null | undefined }) {
  const { t } = useTranslation()
  if (message === null || message === undefined) return null
  return (
    <p role="alert" className="mt-1 text-[12px] text-red">
      {t(message, { year: new Date().getFullYear() })}
    </p>
  )
}

export function Field({
  label,
  unit,
  error,
  tag,
  children,
}: {
  label: string
  unit?: string
  error?: string | null
  tag?: "required" | "optional"
  children: React.ReactNode
}) {
  const { t } = useTranslation()
  return (
    <label className="block min-w-0">
      <span className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-[13px] font-semibold">
          {label}
          {unit !== undefined ? <span className="ms-1 font-normal text-mut">({unit})</span> : null}
        </span>
        {tag !== undefined ? (
          <span
            className={cn(
              "rounded-full px-2 py-0.5 text-[12px] font-semibold",
              tag === "required" ? "bg-[#FEF3C7] text-amb" : "bg-[#E5E7EB] text-mut",
            )}
          >
            {t(`blocks.${tag}`)}
          </span>
        ) : null}
      </span>
      {children}
      <FormError message={error} />
    </label>
  )
}

export type DraftRow = { key: string; pct: string; hours: string }

let rowSeq = 0
export function draftRows(rows: CalibrationRow[]): DraftRow[] {
  return rows.map((row) => ({
    key: `r${(rowSeq += 1)}`,
    pct: String(row.speed_pct),
    hours: row.hours_per_circle,
  }))
}

export function newDraftRow(): DraftRow {
  return { key: `r${(rowSeq += 1)}`, pct: "", hours: "" }
}

/** Checks the rows before sending; the server checks them again. */
export function checkRows(rows: DraftRow[]): { errors: Record<string, string>; body: CalibrationRow[] | null } {
  const errors: Record<string, string> = {}
  const seen = new Set<number>()
  const body: CalibrationRow[] = []
  for (const row of rows) {
    const pct = Number(row.pct.trim())
    if (integerKind(row.pct) !== "ok" || pct < 1 || pct > 100) {
      errors[`${row.key}.pct`] = "pivots.errors.speedRange"
    } else if (seen.has(pct)) {
      errors[`${row.key}.pct`] = "pivots.errors.duplicateSpeed"
    } else {
      seen.add(pct)
    }
    if (decimalKind(row.hours) !== "ok") {
      errors[`${row.key}.hours`] = "pivots.errors.hoursPositive"
    }
    body.push({ speed_pct: pct, hours_per_circle: row.hours.trim().replace(",", ".") })
  }
  return { errors, body: Object.keys(errors).length === 0 ? body : null }
}

/** Speed % -> hours per circle rows, with add and remove. */
export function CalibrationEditor({
  rows,
  onChange,
  errors,
  disabled = false,
}: {
  rows: DraftRow[]
  onChange: (rows: DraftRow[]) => void
  errors: Record<string, string>
  disabled?: boolean
}) {
  const { t } = useTranslation()
  function update(key: string, patch: Partial<DraftRow>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...patch } : row)))
  }
  return (
    <div className="flex flex-col gap-2">
      {rows.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line px-3 py-4 text-[13px] text-mut">
          {t("pivots.speeds.empty")}
        </p>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_44px] gap-2 text-[12px] font-semibold text-mut">
          <span>
            {t("pivots.speeds.speed")} ({UNIT_PERCENT})
          </span>
          <span>
            {t("pivots.speeds.hours")} ({UNIT_HOURS})
          </span>
          <span />
        </div>
      )}
      {rows.map((row, index) => (
        <div key={row.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_44px] items-start gap-2">
          <div className="min-w-0">
            <input
              className={inputClass}
              inputMode="numeric"
              aria-label={t("pivots.speeds.speedRow", { n: index + 1 })}
              value={row.pct}
              disabled={disabled}
              onChange={(event) => update(row.key, { pct: event.target.value })}
            />
            <FormError message={errors[`${row.key}.pct`]} />
          </div>
          <div className="min-w-0">
            <input
              className={inputClass}
              inputMode="decimal"
              aria-label={t("pivots.speeds.hoursRow", { n: index + 1 })}
              value={row.hours}
              disabled={disabled}
              onChange={(event) => update(row.key, { hours: event.target.value })}
            />
            <FormError message={errors[`${row.key}.hours`]} />
          </div>
          {disabled ? (
            <span />
          ) : (
            <button
              type="button"
              className="flex size-11 items-center justify-center rounded-full text-mut hover:bg-[#F3F4F6]"
              aria-label={t("pivots.speeds.remove", { n: index + 1 })}
              onClick={() => onChange(rows.filter((item) => item.key !== row.key))}
            >
              <Trash2 className="size-4" aria-hidden="true" />
            </button>
          )}
        </div>
      ))}
      {disabled ? null : (
        <button
          type="button"
          className={cn(outlineButton, "self-start gap-1.5")}
          onClick={() => onChange([...rows, newDraftRow()])}
        >
          <Plus className="size-4" aria-hidden="true" />
          {t("pivots.speeds.add")}
        </button>
      )}
    </div>
  )
}

async function refreshPivot(queryClient: ReturnType<typeof useQueryClient>, blockId: string) {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: pivotKey(blockId) }),
    queryClient.invalidateQueries({ queryKey: calibrationKey(blockId) }),
    queryClient.invalidateQueries({ queryKey: historyKey(blockId) }),
    queryClient.invalidateQueries({ queryKey: ["pivot", blockId, "speed"] }),
  ])
}

/**
 * "Add <pct> % to calibration": the estimated hours are pre-filled but editable, and the row is
 * saved only when the person confirms.
 */
export function AddToCalibrationModal({
  blockId,
  pct,
  estimatedHours,
  open,
  onClose,
}: {
  blockId: string
  pct: number
  estimatedHours: string
  open: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [hours, setHours] = useState(estimatedHours)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function confirm() {
    if (decimalKind(hours) !== "ok") {
      setError("pivots.errors.hoursPositive")
      return
    }
    setBusy(true)
    setError(null)
    try {
      const current = await apiGet<Calibration>(`${pivotPath(blockId)}/calibration`)
      const rows = [
        ...current.rows.filter((row) => row.speed_pct !== pct),
        { speed_pct: pct, hours_per_circle: hours.trim().replace(",", ".") },
      ]
      await apiSend<Calibration>(
        "PUT",
        `${pivotPath(blockId)}/calibration`,
        { rows },
        { "If-Match": String(current.version) },
      )
      await refreshPivot(queryClient, blockId)
      onClose()
    } catch (caught) {
      const messages = errorMessages(caught)
      setError(messages.general ?? Object.values(messages.fields)[0] ?? "pivots.errors.save")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy="add-calibration-title"
      title={t("pivots.calc.addTitle", { pct })}
      sub={t("pivots.calc.addText")}
      footer={
        <div className="flex justify-end gap-2">
          <button type="button" className={outlineButton} onClick={onClose}>
            {t("journal.cancel")}
          </button>
          <button type="button" className={primaryButton} disabled={busy} onClick={() => void confirm()}>
            {busy ? t("pivots.saving") : t("pivots.calc.addConfirm")}
          </button>
        </div>
      }
    >
      <Field label={t("pivots.speeds.hours")} unit={UNIT_HOURS} error={error}>
        <input
          className={inputClass}
          inputMode="decimal"
          value={hours}
          onChange={(event) => setHours(event.target.value)}
        />
      </Field>
    </Modal>
  )
}

/** Manual correction of the hour meter; the reason is required. */
export function HourMeterModal({
  blockId,
  pivot,
  open,
  onClose,
}: {
  blockId: string
  pivot: Pivot
  open: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [value, setValue] = useState(pivot.hour_meter_h ?? "")
  const [reason, setReason] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function save() {
    const next: Record<string, string> = {}
    const kind = decimalKind(value)
    if (kind !== "ok" && !(kind === "nonpositive" && Number(value.replace(",", ".")) === 0)) {
      next.value_h = "pivots.errors.hourMeterInvalid"
    }
    if (reason.trim() === "") next.reason = "pivots.errors.reasonRequired"
    setErrors(next)
    setGeneral(null)
    if (Object.keys(next).length > 0) return
    setBusy(true)
    try {
      await apiSend<Pivot>(
        "PUT",
        `${pivotPath(blockId)}/hour-meter`,
        { value_h: value.trim().replace(",", "."), reason: reason.trim() },
        { "If-Match": String(pivot.version) },
      )
      await refreshPivot(queryClient, blockId)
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
      open={open}
      onClose={onClose}
      labelledBy="hour-meter-title"
      title={t("pivots.hourMeter.correctTitle")}
      sub={t("pivots.hourMeter.correctText")}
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
        <Field label={t("pivots.hourMeter.reading")} unit={UNIT_HOURS} error={errors.value_h}>
          <input
            className={inputClass}
            inputMode="decimal"
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </Field>
        <Field label={t("pivots.reason")} tag="required" error={errors.reason}>
          <input
            className={inputClass}
            value={reason}
            maxLength={500}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

/** Back on the start side, Skip and Next on the end side (mirrors in Arabic). */
export function StepFooter({
  onBack,
  busy,
  nextLabel,
  onSkip,
  general,
}: {
  onBack: () => void
  busy: boolean
  nextLabel?: string
  onSkip?: () => void
  general?: string | null
}) {
  const { t } = useTranslation()
  return (
    <div className="mt-4 flex flex-col gap-2 border-t border-line pt-4">
      <FormError message={general} />
      <div className="flex items-center justify-between gap-2">
        <button type="button" className={outlineButton} onClick={onBack}>
          {t("blocks.back")}
        </button>
        <div className="flex items-center gap-2">
          {onSkip !== undefined ? (
            <button type="button" className={outlineButton} disabled={busy} onClick={onSkip}>
              {t("pivots.wizard.skip")}
            </button>
          ) : null}
          <button type="submit" className={primaryButton} disabled={busy}>
            {busy ? t("pivots.saving") : (nextLabel ?? t("blocks.next"))}
          </button>
        </div>
      </div>
    </div>
  )
}

/** A typed coordinate in range, or null. */
export function coordinate(value: string, limit: number): string | null {
  const text = value.trim().replace(",", ".")
  if (!/^-?\d{1,3}(\.\d+)?$/.test(text)) return null
  const parsed = Number(text)
  return Number.isFinite(parsed) && Math.abs(parsed) <= limit ? text : null
}

/** An optional positive decimal field: "" -> null, otherwise the wire value or an error. */
export function optionalPositive(value: string, allowZero = false): { wire: string | null; error: string | null } {
  if (value.trim() === "") return { wire: null, error: null }
  const kind = decimalKind(value)
  const wire = value.trim().replace(",", ".")
  if (kind === "ok") return { wire, error: null }
  if (allowZero && kind === "nonpositive" && Number(wire) === 0) return { wire, error: null }
  return { wire: null, error: kind === "nonpositive" ? "blocks.errors.positive" : "blocks.errors.number" }
}
