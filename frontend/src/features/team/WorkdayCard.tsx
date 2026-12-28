import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { canAdd } from "../../lib/access"
import { apiGet, apiSend } from "../../lib/api"
import { FormError, cardClass, inputClass, primaryButton } from "../pivots/ui"
import { FieldLabel, LoadError } from "../weather/ui"
import { attendanceErrors, attendanceKey, isConflict, workdayKey, type Workday, type WorkdayTimes } from "./attendance"

const FIELDS = ["workday_start", "workday_end", "late_after"] as const

function WorkdayForm({ farmId, workday }: { farmId: string; workday: Workday }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { access } = useAuth()
  const mayEdit = canAdd(access, "farm_settings")
  const [draft, setDraft] = useState<WorkdayTimes>(workday)
  const [errors, setErrors] = useState<{ form: string | null; fields: Record<string, string> }>({
    form: null,
    fields: {},
  })
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const changed = FIELDS.some((field) => (draft[field] ?? "") !== (workday[field] ?? ""))

  async function save() {
    setSaving(true)
    setErrors({ form: null, fields: {} })
    try {
      const next = await apiSend<Workday>(
        "PUT",
        `/v1/farms/${farmId}/workday`,
        Object.fromEntries(FIELDS.map((field) => [field, draft[field] || null])),
        { "If-Match": String(workday.version) },
      )
      queryClient.setQueryData(workdayKey(farmId), next)
      void queryClient.invalidateQueries({ queryKey: attendanceKey(farmId) })
      setSaved(true)
    } catch (error) {
      setErrors(attendanceErrors(error))
      // The farm changed elsewhere: take its new version, keep what was typed.
      if (isConflict(error)) void queryClient.invalidateQueries({ queryKey: workdayKey(farmId) })
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
        {FIELDS.map((field) => (
          <label key={field} className="block min-w-0">
            <FieldLabel label={t(`workday.${field}`)} />
            <input
              type="time"
              dir="ltr"
              className={`${inputClass} disabled:bg-[#F9FAFB] disabled:text-mut`}
              disabled={!mayEdit}
              value={draft[field] ?? ""}
              aria-invalid={errors.fields[field] !== undefined}
              onChange={(event) => {
                setSaved(false)
                setDraft({ ...draft, [field]: event.target.value })
              }}
            />
            <FormError message={errors.fields[field]} />
          </label>
        ))}
      </div>
      <p className="mt-2 text-[12px] text-mut">{t("workday.hint")}</p>
      {mayEdit ? (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="button"
            className={primaryButton}
            disabled={saving || !changed}
            onClick={() => void save()}
          >
            {t(saving ? "workday.saving" : "workday.save")}
          </button>
          {saved && !changed ? (
            <span role="status" className="text-[13px] font-semibold text-pri">
              {t("workday.saved")}
            </span>
          ) : null}
          <FormError message={errors.form} />
        </div>
      ) : (
        <p className="mt-2 text-[12px] text-mut">{t("workday.viewOnly")}</p>
      )}
    </>
  )
}

/** Settings › Farm details: workday start and end, and the time after which an arrival is late. */
export function WorkdayCard() {
  const { t } = useTranslation()
  const { currentFarmId } = useAuth()
  const query = useQuery({
    queryKey: workdayKey(currentFarmId),
    queryFn: () => apiGet<Workday>(`/v1/farms/${currentFarmId}/workday`),
    enabled: currentFarmId !== null,
  })
  if (currentFarmId === null) return null
  return (
    <section id="workday" className={cardClass}>
      <h2 className="text-[16px] font-bold">{t("workday.title")}</h2>
      <p className="mt-1 text-[13px] text-mut">{t("workday.sub")}</p>
      {query.isPending ? (
        <div className="mt-3 h-24 animate-pulse rounded-xl bg-[#E5E7EB]" />
      ) : query.isError ? (
        <LoadError onRetry={() => void query.refetch()} />
      ) : (
        <WorkdayForm key={currentFarmId} farmId={currentFarmId} workday={query.data} />
      )}
    </section>
  )
}
