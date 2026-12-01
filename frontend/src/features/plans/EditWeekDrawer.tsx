import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { localizedName } from "../blocks/types"
import { isoWeekText } from "../journal/display"
import type { CatalogStage } from "../stages/types"
import { formatMediumDate } from "../weather/format"
import { FieldError, FieldLabel, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import { planErrorState } from "./errors"
import type { CropPlanOut, CropPlanWeek } from "./types"

function normalizeNumberInput(raw: string): { valid: boolean; value: string | null } {
  const trimmed = raw.trim().replace(",", ".")
  if (trimmed === "") return { valid: true, value: null }
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return { valid: false, value: null }
  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed) || parsed < 0) return { valid: false, value: null }
  return { valid: true, value: trimmed }
}

function EditWeekForm({
  blockId,
  version,
  week,
  stages,
  lang,
  onClose,
  onSaved,
  onConflict,
}: {
  blockId: string
  version: number
  week: CropPlanWeek
  stages: CatalogStage[]
  lang: string
  onClose: () => void
  onSaved: () => void
  onConflict: () => void
}) {
  const { t } = useTranslation()
  const [stageCode, setStageCode] = useState(week.plan.stage_code ?? "")
  const [irrigationMm, setIrrigationMm] = useState(week.plan.irrigation_mm ?? "")
  const [nKgHa, setNKgHa] = useState(week.plan.n_kg_ha ?? "")
  const [pKgHa, setPKgHa] = useState(week.plan.p_kg_ha ?? "")
  const [kKgHa, setKKgHa] = useState(week.plan.k_kg_ha ?? "")
  const [treatments, setTreatments] = useState(week.plan.treatments ?? "")
  const [notes, setNotes] = useState(week.plan.notes ?? "")
  const [reason, setReason] = useState("")
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  async function submit() {
    const errors: Record<string, string> = {}
    const irr = normalizeNumberInput(irrigationMm)
    const nVal = normalizeNumberInput(nKgHa)
    const pVal = normalizeNumberInput(pKgHa)
    const kVal = normalizeNumberInput(kKgHa)

    if (!irr.valid) errors.irrigation_mm = "plans.errors.invalidNumber"
    if (!nVal.valid) errors.n_kg_ha = "plans.errors.invalidNumber"
    if (!pVal.valid) errors.p_kg_ha = "plans.errors.invalidNumber"
    if (!kVal.valid) errors.k_kg_ha = "plans.errors.invalidNumber"
    if (reason.trim() === "") errors.reason = "plans.errors.reasonRequired"

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      setFormError(null)
      return
    }

    setSaving(true)
    setFieldErrors({})
    setFormError(null)
    try {
      await apiSend<CropPlanOut>(
        "PATCH",
        `/v1/blocks/${blockId}/crop-plan/weeks/${encodeURIComponent(week.week_start)}`,
        {
          stage_code: stageCode.trim() === "" ? null : stageCode.trim(),
          irrigation_mm: irr.value,
          n_kg_ha: nVal.value,
          p_kg_ha: pVal.value,
          k_kg_ha: kVal.value,
          treatments: treatments.trim() === "" ? null : treatments.trim(),
          notes: notes.trim() === "" ? null : notes.trim(),
          reason: reason.trim(),
        },
        { "If-Match": String(version) },
      )
      onSaved()
      onClose()
    } catch (error: unknown) {
      const state = planErrorState(error)
      setFieldErrors(state.fields)
      setFormError(state.form)
      if (state.conflict) {
        onConflict()
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault()
        void submit()
      }}
    >
      <label className="block">
        <FieldLabel label={t("plans.cropPlan.colStage")} tag="optional" />
        {stages.length > 0 ? (
          <select
            className={fieldClass}
            value={stageCode}
            onChange={(event) => setStageCode(event.target.value)}
          >
            <option value="">{t("plans.cropPlan.edit.noStage")}</option>
            {stages.map((stage) => (
              <option key={stage.code} value={stage.code}>
                {localizedName(stage.name, lang)} ({stage.code})
              </option>
            ))}
          </select>
        ) : (
          <input
            type="text"
            className={fieldClass}
            value={stageCode}
            onChange={(event) => setStageCode(event.target.value)}
            placeholder={t("plans.cropPlan.edit.stagePlaceholder")}
          />
        )}
        <FieldError message={fieldErrors.stage_code} />
      </label>

      <label className="block">
        <FieldLabel label={t("plans.cropPlan.colIrrigation")} tag="optional" />
        <input
          type="text"
          inputMode="decimal"
          dir="ltr"
          className={fieldClass}
          value={irrigationMm}
          onChange={(event) => setIrrigationMm(event.target.value)}
          placeholder="0"
        />
        <FieldError message={fieldErrors.irrigation_mm} />
      </label>

      <div className="grid grid-cols-3 gap-2.5">
        <label className="block">
          <FieldLabel label={t("plans.cropPlan.edit.nKgHa")} />
          <input
            type="text"
            inputMode="decimal"
            dir="ltr"
            className={fieldClass}
            value={nKgHa}
            onChange={(event) => setNKgHa(event.target.value)}
            placeholder="0"
          />
          <FieldError message={fieldErrors.n_kg_ha} />
        </label>
        <label className="block">
          <FieldLabel label={t("plans.cropPlan.edit.pKgHa")} />
          <input
            type="text"
            inputMode="decimal"
            dir="ltr"
            className={fieldClass}
            value={pKgHa}
            onChange={(event) => setPKgHa(event.target.value)}
            placeholder="0"
          />
          <FieldError message={fieldErrors.p_kg_ha} />
        </label>
        <label className="block">
          <FieldLabel label={t("plans.cropPlan.edit.kKgHa")} />
          <input
            type="text"
            inputMode="decimal"
            dir="ltr"
            className={fieldClass}
            value={kKgHa}
            onChange={(event) => setKKgHa(event.target.value)}
            placeholder="0"
          />
          <FieldError message={fieldErrors.k_kg_ha} />
        </label>
      </div>

      <label className="block">
        <FieldLabel label={t("plans.cropPlan.colTreatments")} tag="optional" />
        <input
          type="text"
          className={fieldClass}
          value={treatments}
          onChange={(event) => setTreatments(event.target.value)}
          placeholder={t("plans.cropPlan.edit.treatmentsPlaceholder")}
        />
        <FieldError message={fieldErrors.treatments} />
      </label>

      <label className="block">
        <FieldLabel label={t("plans.cropPlan.colNotes")} tag="optional" />
        <textarea
          rows={2}
          className="w-full rounded-[10px] border border-[#C7D2C9] bg-white px-3 py-2 text-[13px] outline-none focus:ring-2 focus:ring-mint"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
        <FieldError message={fieldErrors.notes} />
      </label>

      <label className="block">
        <FieldLabel label={t("plans.cropPlan.edit.reason")} tag="required" />
        <textarea
          rows={2}
          className="w-full rounded-[10px] border border-[#C7D2C9] bg-white px-3 py-2 text-[13px] outline-none focus:ring-2 focus:ring-mint"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder={t("plans.cropPlan.edit.reasonPlaceholder")}
        />
        <FieldError message={fieldErrors.reason} />
      </label>

      {formError !== null ? (
        <div
          role="alert"
          className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
        >
          {t(formError)}
        </div>
      ) : null}

      <div className="flex items-center justify-end gap-2 pt-2">
        <button type="button" className={outlineBtn} onClick={onClose} disabled={saving}>
          {t("plans.cancel")}
        </button>
        <button
          type="submit"
          className={`${primaryBtn} disabled:opacity-60`}
          disabled={saving}
        >
          {saving ? t("plans.saving") : t("plans.save")}
        </button>
      </div>
    </form>
  )
}

export function EditWeekDrawer({
  open,
  onOpenChange,
  blockId,
  blockName,
  version,
  week,
  stages,
  lang,
  onSaved,
  onConflict,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  blockId: string
  blockName: string
  version: number
  week: CropPlanWeek | null
  stages: CatalogStage[]
  lang: string
  onSaved: () => void
  onConflict: () => void
}) {
  const { t } = useTranslation()
  const weekLabel =
    week !== null
      ? t("journal.isoWeek", { week: isoWeekText(week.week_start, lang) })
      : ""
  const subLabel =
    week !== null ? formatMediumDate(week.week_start, lang) : undefined

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={blockName}
      title={t("plans.cropPlan.edit.title", { week: weekLabel })}
      sub={subLabel}
    >
      {open && week !== null ? (
        <EditWeekForm
          key={week.week_start}
          blockId={blockId}
          version={version}
          week={week}
          stages={stages}
          lang={lang}
          onClose={() => onOpenChange(false)}
          onSaved={onSaved}
          onConflict={onConflict}
        />
      ) : null}
    </Drawer>
  )
}
