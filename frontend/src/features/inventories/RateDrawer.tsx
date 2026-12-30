import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { Field, FormError, inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { ChoiceRow } from "../team/ChoiceRow"
import { WORKER_ROLES, type WorkerRole } from "../team/types"
import { isDecimal, wireDecimal } from "../weather/format"
import type { MachineRate, WorkerRate } from "./costSettings"
import { inventoryErrorState } from "./errors"
import { DateInput } from "../../components/DateInput"

const FORM_ID = "cost-rate"

export type RateTarget =
  | { kind: "wage"; rate: WorkerRate | null }
  | { kind: "machine"; rate: MachineRate | null }

type Option = { id: string; name: string }

/** Add or change a wage or a running cost with its start date (D-129). Mounted while open. */
export function RateDrawer({
  farmId,
  target,
  people,
  machines,
  today,
  onClose,
  onSaved,
}: {
  farmId: string
  target: RateTarget
  people: Option[]
  machines: Option[]
  today: string
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const { kind, rate } = target
  const wage = kind === "wage"
  const [whoKind, setWhoKind] = useState<"role" | "person">("role")
  const [role, setRole] = useState<WorkerRole>("worker")
  const [workerId, setWorkerId] = useState("")
  const [machineId, setMachineId] = useState("")
  const [validFrom, setValidFrom] = useState(rate?.valid_from ?? today)
  const [amount, setAmount] = useState(rate?.dzd_per_h ?? "")
  const [reason, setReason] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    const wire = wireDecimal(amount)
    if (wire === null || !isDecimal(amount) || Number(wire) <= 0) next.dzd_per_h = "inventories.errors.price"
    if (validFrom === "") next.valid_from = "journal.errors.date"
    if (rate === null) {
      if (wage && whoKind === "person" && workerId === "") next.worker_id = "inventories.errors.personOrJob"
      if (!wage && machineId === "") next.machine_id = "inventories.errors.machine"
    } else if (reason.trim() === "") {
      next.reason = "inventories.errors.reason"
    }
    setErrors(next)
    setFormError(null)
    if (Object.keys(next).length > 0) return
    const path = wage ? "worker-rates" : "machine-rates"
    const common = {
      resource: wage ? "labour_h" : "machine_h",
      valid_from: validFrom,
      dzd_per_h: wire,
    }
    setSaving(true)
    try {
      if (rate !== null) {
        await apiSend("PATCH", `/v1/${path}/${rate.id}`, { ...common, reason: reason.trim() }, {
          "If-Match": String(rate.version),
        })
      } else {
        const who = whoKind === "person" ? { worker_id: workerId } : { role }
        await apiSend("POST", `/v1/farms/${farmId}/${path}`, {
          ...common,
          ...(wage ? who : { machine_id: machineId }),
        })
      }
    } catch (error) {
      const parsed = inventoryErrorState(error)
      setErrors(parsed.fields)
      setFormError(parsed.form)
      setSaving(false)
      return
    }
    onSaved()
    onClose()
  }

  const select = (value: string, onChange: (next: string) => void, options: Option[]) => (
    <select className={inputClass} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{t("costSettings.choose")}</option>
      {options.map((item) => (
        <option key={item.id} value={item.id}>
          {item.name}
        </option>
      ))}
    </select>
  )

  let editedName: string | null = null
  if (target.kind === "machine") editedName = target.rate?.machine_name ?? null
  else if (target.rate !== null) {
    editedName =
      target.rate.worker_name ?? (target.rate.role === null ? null : t(`team.roles.${target.rate.role}`))
  }

  return (
    <Drawer
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      crumb={t("inventories.tabs.costs")}
      title={t(`costSettings.${wage ? "wage" : "machine"}${rate === null ? "Add" : "Edit"}`)}
      footer={
        <div className="flex justify-end gap-2">
          <button type="button" className={outlineButton} onClick={onClose}>
            {t("journal.cancel")}
          </button>
          <button type="submit" form={FORM_ID} className={primaryButton} disabled={saving}>
            {t("journal.save")}
          </button>
        </div>
      }
    >
      <form id={FORM_ID} className="flex flex-col gap-4" onSubmit={(event) => void submit(event)}>
        {rate !== null ? <p className="text-[14px] font-semibold">{editedName}</p> : null}
        {rate === null && wage ? (
          <>
            {people.length > 0 ? (
              <ChoiceRow
                label={t("costSettings.wageFor")}
                options={[
                  { id: "role" as const, label: t("costSettings.aJob") },
                  { id: "person" as const, label: t("costSettings.aPerson") },
                ]}
                value={whoKind}
                onChange={setWhoKind}
              />
            ) : null}
            {whoKind === "person" ? (
              <Field label={t("costSettings.aPerson")} tag="required" error={errors.worker_id}>
                {select(workerId, setWorkerId, people)}
              </Field>
            ) : (
              <Field label={t("costSettings.aJob")} tag="required" error={errors.role ?? errors.worker_id}>
                <select
                  className={inputClass}
                  value={role}
                  onChange={(event) => setRole(event.target.value as WorkerRole)}
                >
                  {(["owner", ...WORKER_ROLES] as WorkerRole[]).map((item) => (
                    <option key={item} value={item}>
                      {t(`team.roles.${item}`)}
                    </option>
                  ))}
                </select>
              </Field>
            )}
          </>
        ) : null}
        {rate === null && !wage ? (
          <Field label={t("costSettings.machine")} tag="required" error={errors.machine_id}>
            {select(machineId, setMachineId, machines)}
          </Field>
        ) : null}
        <Field label={t("costSettings.perHour")} tag="required" error={errors.dzd_per_h}>
          <input
            className={inputClass}
            inputMode="decimal"
            dir="ltr"
            lang="en"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </Field>
        <Field label={t("inventories.prices.validFrom")} tag="required" error={errors.valid_from}>
          <DateInput
            dir="ltr"
            className={inputClass}
            value={validFrom}
            onChange={(event) => setValidFrom(event.target.value)}
          />
        </Field>
        {rate !== null ? (
          <Field label={t("inventories.prices.reason")} tag="required" error={errors.reason}>
            <textarea
              className={`${inputClass} h-20 py-2`}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
            <span className="mt-1 block text-[12px] text-mut">{t("costSettings.reasonHint")}</span>
          </Field>
        ) : null}
        <FormError message={formError} />
      </form>
    </Drawer>
  )
}
