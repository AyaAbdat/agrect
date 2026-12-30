import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Modal } from "../../components/Modal"
import { apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { shownMoney } from "../inventories/money"
import { resourceLabel } from "../costs/labels"
import { Field, FormError, inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { asNumber, formatMediumDate, isDecimal, wireDecimal } from "../weather/format"
import { DoneByField } from "./DoneByField"
import { teamErrorState } from "./errors"
import type { MachineCategory } from "./types"
import { DateInput } from "../../components/DateInput"

type TaskMachine = { id: string; name: string; category: MachineCategory }

export type Job = {
  date: string
  hours: string
  tractor: TaskMachine | null
  implement: TaskMachine | null
  cost: {
    lines: { item: "person" | "tractor" | "implement"; hours: string; dzd_per_h: string; dzd: string }[]
    total_dzd: string | null
    missing_prices: string[]
    labour_counted: boolean
    equipment_counted: boolean
    money_hidden?: boolean
  }
}

export type JobDraft = { hours: string; date: string; tractor: string; implement: string }

export function jobDraft(job: Job | null | undefined): JobDraft {
  return {
    hours: job?.hours ?? "",
    date: job?.date ?? "",
    tractor: job?.tractor?.id ?? "",
    implement: job?.implement?.id ?? "",
  }
}

/** Body fields for the API, or the errors to show. No hours: no job is recorded. */
export function jobBody(draft: JobDraft): { body: Record<string, string | null>; errors: Record<string, string> } {
  const hours = draft.hours.trim() === "" ? null : wireDecimal(draft.hours)
  const errors: Record<string, string> = {}
  const usesMachine = draft.tractor !== "" || draft.implement !== ""
  if (draft.hours.trim() === "" ? usesMachine : hours === null || !isDecimal(draft.hours) || Number(hours) <= 0) {
    errors.hours = "tasks.job.errors.hours"
  }
  return {
    errors,
    body: {
      hours,
      // Empty: the server takes the farm's today.
      job_date: hours === null || draft.date === "" ? null : draft.date,
      tractor_id: draft.tractor === "" ? null : draft.tractor,
      implement_id: draft.implement === "" ? null : draft.implement,
    },
  }
}

/** Hours, day, tractor and implement of a finished task (D-129). */
export function JobFields({
  farmId,
  draft,
  onChange,
  errors,
}: {
  farmId: string
  draft: JobDraft
  onChange: (next: JobDraft) => void
  errors: Record<string, string>
}) {
  const { t } = useTranslation()
  const machinesQuery = useQuery({
    queryKey: ["task-machines", farmId],
    queryFn: () => apiGet<{ machines: TaskMachine[] }>(`/v1/farms/${farmId}/task-machines`),
  })
  const machines = machinesQuery.data?.machines ?? []
  const picker = (field: "tractor" | "implement", category: MachineCategory) => (
    <Field label={t(`tasks.job.${field}`)} tag="optional" error={errors[`${field}_id`]}>
      <select
        className={inputClass}
        value={draft[field]}
        onChange={(event) => onChange({ ...draft, [field]: event.target.value })}
      >
        <option value="">{t("tasks.job.none")}</option>
        {machines
          .filter((machine) => machine.category === category)
          .map((machine) => (
            <option key={machine.id} value={machine.id}>
              {machine.name}
            </option>
          ))}
      </select>
    </Field>
  )
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-2.5">
        <Field label={t("tasks.job.hours")} unit={UNIT_HOURS} tag="optional" error={errors.hours}>
          <input
            className={inputClass}
            inputMode="decimal"
            dir="ltr"
            lang="en"
            value={draft.hours}
            onChange={(event) => onChange({ ...draft, hours: event.target.value })}
          />
        </Field>
        <Field label={t("tasks.job.date")} tag="optional" error={errors.job_date}>
          <DateInput
            dir="ltr"
            className={inputClass}
            value={draft.date}
            onChange={(event) => onChange({ ...draft, date: event.target.value })}
          />
        </Field>
      </div>
      {picker("tractor", "powered")}
      {picker("implement", "implement")}
      {machinesQuery.isError ? <FormError message="tasks.job.errors.machines" /> : null}
      <p className="text-[12px] text-mut">{t("tasks.job.hint")}</p>
    </div>
  )
}

/** Finish a task: who did it, and optionally the hours and machines. */
export function FinishTaskModal({
  farmId,
  task,
  onClose,
  onSaved,
}: {
  farmId: string
  task: { id: string; title: string; version: number }
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const [doneBy, setDoneBy] = useState<string | null>(null)
  const [draft, setDraft] = useState<JobDraft>(jobDraft(null))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit() {
    const job = jobBody(draft)
    setErrors(job.errors)
    setFormError(null)
    if (Object.keys(job.errors).length > 0) return
    setSaving(true)
    try {
      await apiSend(
        "PATCH",
        `/v1/farms/${farmId}/tasks/${task.id}`,
        { status: "done", done_by_worker_id: doneBy, ...job.body },
        { "If-Match": String(task.version) },
      )
    } catch (error) {
      const parsed = teamErrorState(error)
      setErrors(parsed.fields)
      setFormError(parsed.form)
      setSaving(false)
      return
    }
    onSaved()
    onClose()
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={t("tasks.job.finishTitle")}
      sub={task.title}
      labelledBy="finish-task-title"
      footer={
        <>
          <button type="button" className={outlineButton} onClick={onClose}>
            {t("plans.cancel")}
          </button>
          <button type="button" className={primaryButton} disabled={saving} onClick={() => void submit()}>
            {saving ? t("plans.saving") : t("tasks.moveTo.done")}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <DoneByField value={doneBy} onChange={setDoneBy} />
        <JobFields farmId={farmId} draft={draft} onChange={setDraft} errors={errors} />
        <FormError message={formError} />
      </div>
    </Modal>
  )
}

/** "4 h · 12 Dec · Tractor · Plough" and what it cost, calculated by the server. */
export function JobSummary({ job }: { job: Job }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { cost } = job
  const parts = [
    t("team.machines.hoursValue", { hours: formatNumber(asNumber(job.hours), 1, lang) }),
    formatMediumDate(job.date, lang),
    job.tractor?.name,
    job.implement?.name,
  ].filter((part) => part !== undefined)
  return (
    <div className="mt-1 text-[12px] text-mut">
      <p>{parts.join(" · ")}</p>
      {cost.lines.length > 0 ? (
        <p>
          {t("tasks.job.cost")}{" "}
          <span dir="ltr" className="font-semibold text-text">
            {shownMoney(cost, cost.total_dzd, lang, t)} {t("common.dzd")}
          </span>{" "}
          ({t("weather.calculated")})
        </p>
      ) : null}
      {cost.missing_prices.length > 0 ? (
        <p className="text-amb">
          {t("tasks.job.missing", {
            names: cost.missing_prices.map((name) => resourceLabel(name, t)).join(", "),
          })}
        </p>
      ) : null}
      {!cost.labour_counted ? <p>{t("costs.labourFixed")}</p> : null}
      {!cost.equipment_counted && (job.tractor !== null || job.implement !== null) ? (
        <p>{t("costs.equipmentFixed")}</p>
      ) : null}
    </div>
  )
}
