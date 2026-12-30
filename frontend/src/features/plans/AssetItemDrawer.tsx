import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { ApiError, apiSend } from "../../lib/api"
import { FieldError, FieldLabel, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import type { MaintenancePlanItem } from "./types"
import { DateInput } from "../../components/DateInput"

const ASSET_KINDS = ["pump", "filter", "valve", "sprayer", "water_source", "other"] as const

type FieldErrors = Record<string, string>

function errorKey(code: string): string {
  const known: Record<string, string> = {
    "maintenance_item.reason_required": "plans.errors.reasonRequired",
    "maintenance_item.name_required": "plans.maintenance.item.nameRequired",
    "maintenance_item.task_required": "plans.maintenance.item.taskRequired",
    "conflict.version": "plans.errors.conflict",
    "conflict.version_required": "plans.errors.conflict",
  }
  return known[code] ?? "plans.errors.save"
}

function AssetItemForm({
  farmId,
  blockId,
  item,
  onClose,
  onSaved,
}: {
  farmId: string
  blockId: string | null
  item: MaintenancePlanItem | null
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const editing = item !== null
  const [kind, setKind] = useState<string>(item?.kind ?? "filter")
  const [name, setName] = useState(item?.equipment ?? "")
  const [task, setTask] = useState(item?.task ?? "")
  const [intervalDays, setIntervalDays] = useState(
    item?.interval_days !== null && item?.interval_days !== undefined
      ? String(item.interval_days)
      : "",
  )
  const [lastDone, setLastDone] = useState(item?.last_done ?? "")
  const [reason, setReason] = useState("")
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit() {
    const next: FieldErrors = {}
    const days = intervalDays.trim()
    if (name.trim() === "") next.name = "plans.maintenance.item.nameRequired"
    if (task.trim() === "") next.task = "plans.maintenance.item.taskRequired"
    if (days !== "" && !/^[1-9]\d*$/.test(days)) {
      next.interval_days = "plans.maintenance.item.intervalInvalid"
    }
    if (editing && reason.trim() === "") next.reason = "plans.errors.reasonRequired"
    if (Object.keys(next).length > 0) {
      setErrors(next)
      return
    }
    setSaving(true)
    setErrors({})
    setFormError(null)
    const body = {
      name: name.trim(),
      task: task.trim(),
      interval_days: days === "" ? null : Number(days),
      last_done_date: lastDone === "" ? null : lastDone,
    }
    try {
      if (item === null) {
        await apiSend("POST", `/v1/farms/${farmId}/maintenance-items`, {
          ...body,
          asset_kind: kind,
          block_id: blockId,
        })
      } else {
        await apiSend(
          "PATCH",
          `/v1/farms/${farmId}/maintenance-items/${item.id}`,
          { ...body, reason: reason.trim() },
          { "If-Match": String(item.version ?? 1) },
        )
      }
      onSaved()
      onClose()
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        const fields: FieldErrors = {}
        for (const [field, code] of Object.entries(error.fields)) fields[field] = errorKey(code)
        setErrors(fields)
        if (Object.keys(fields).length === 0) setFormError(errorKey(error.code))
      } else {
        setFormError("plans.errors.save")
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
      {!editing ? (
        <label className="block">
          <FieldLabel label={t("plans.maintenance.item.kind")} tag="required" />
          <select className={fieldClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            {ASSET_KINDS.map((option) => (
              <option key={option} value={option}>
                {t(`plans.maintenance.kinds.${option}`)}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <label className="block">
        <FieldLabel label={t("plans.maintenance.colEquipment")} tag="required" />
        <input className={fieldClass} value={name} onChange={(e) => setName(e.target.value)} />
        <FieldError message={errors.name} />
      </label>
      <label className="block">
        <FieldLabel label={t("plans.maintenance.item.task")} tag="required" />
        <input className={fieldClass} value={task} onChange={(e) => setTask(e.target.value)} />
        <FieldError message={errors.task} />
      </label>
      <div className="grid grid-cols-2 gap-2.5">
        <label className="block">
          <FieldLabel label={t("plans.maintenance.item.intervalDays")} tag="optional" />
          <input
            className={fieldClass}
            inputMode="numeric"
            dir="ltr"
            value={intervalDays}
            onChange={(e) => setIntervalDays(e.target.value)}
          />
          <FieldError message={errors.interval_days} />
        </label>
        <label className="block">
          <FieldLabel label={t("plans.maintenance.colLastDone")} tag="optional" />
          <DateInput
            className={fieldClass}
            dir="ltr"
            value={lastDone}
            onChange={(e) => setLastDone(e.target.value)}
          />
        </label>
      </div>
      {editing ? (
        <label className="block">
          <FieldLabel label={t("plans.maintenance.item.reason")} tag="required" />
          <input className={fieldClass} value={reason} onChange={(e) => setReason(e.target.value)} />
          <FieldError message={errors.reason} />
        </label>
      ) : null}
      {formError !== null ? <p className="text-[12px] text-red">{t(formError)}</p> : null}
      <div className="flex justify-end gap-2">
        <button type="button" className={outlineBtn} onClick={onClose}>
          {t("plans.cancel")}
        </button>
        <button type="submit" className={primaryBtn} disabled={saving}>
          {saving ? t("plans.saving") : t("plans.save")}
        </button>
      </div>
    </form>
  )
}

export function AssetItemDrawer({
  open,
  onOpenChange,
  farmId,
  blockId,
  item,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string
  blockId: string | null
  item: MaintenancePlanItem | null
  onSaved: () => void
}) {
  const { t } = useTranslation()
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("plans.maintenance.title")}
      title={item === null ? t("plans.maintenance.item.addTitle") : t("plans.maintenance.item.editTitle")}
    >
      {open ? (
        <AssetItemForm
          key={item?.id ?? "new"}
          farmId={farmId}
          blockId={blockId}
          item={item}
          onClose={() => onOpenChange(false)}
          onSaved={onSaved}
        />
      ) : null}
    </Drawer>
  )
}
