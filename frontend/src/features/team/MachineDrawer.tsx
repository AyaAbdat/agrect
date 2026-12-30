import { useEffect, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { useQuery } from "@tanstack/react-query"
import { useAuth } from "../../app/auth"
import { apiGet, apiSend } from "../../lib/api"
import { canSee, seesMoney } from "../../lib/access"
import { UNIT_HOURS, UNIT_M } from "../../lib/units"
import type { BlockListItem } from "../blocks/types"
import { inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { isDecimal, wireDecimal } from "../weather/format"
import { FieldError, FieldLabel } from "../weather/ui"
import { ChoiceRow } from "./ChoiceRow"
import { teamErrorState } from "./errors"
import {
  FUEL_TYPES,
  MACHINE_CATEGORIES,
  MACHINE_STATUSES,
  MACHINE_TYPES,
  type FuelType,
  type Machine,
  type MachineCategory,
  type MachineStatus,
  type MachineType,
} from "./types"
import { DateInput } from "../../components/DateInput"

const FORM_ID = "team-machine-form"

/** The value to send for an optional number, or an error key. */
function optionalNumber(text: string, positive: boolean): { wire: string | null; bad: boolean } {
  if (text.trim() === "") return { wire: null, bad: false }
  const wire = wireDecimal(text)
  if (wire === null || !isDecimal(text)) return { wire: null, bad: true }
  return { wire, bad: positive ? Number(wire) <= 0 : Number(wire) < 0 }
}

export function MachineDrawer({
  open,
  onOpenChange,
  farmId,
  machine,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string
  machine: Machine | null
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const [name, setName] = useState("")
  const [type, setType] = useState<MachineType>("tractor")
  const [status, setStatus] = useState<MachineStatus>("ok")
  const [engineHours, setEngineHours] = useState("")
  const [readingDate, setReadingDate] = useState("")
  const [category, setCategory] = useState<MachineCategory>("powered")
  const [fuelType, setFuelType] = useState<FuelType | "">("")
  const [nextService, setNextService] = useState("")
  const [width, setWidth] = useState("")
  const [wearParts, setWearParts] = useState("")
  const [blockId, setBlockId] = useState("")
  const [purchase, setPurchase] = useState("")
  const [purchaseDate, setPurchaseDate] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const { access } = useAuth()
  const showPurchase = seesMoney(access, "fuel_genset")
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: open && canSee(access, "blocks_maps"),
  })
  const implement = category === "implement"

  useEffect(() => {
    if (!open) return
    setCategory(machine?.category ?? "powered")
    setFuelType(machine?.fuel_type ?? "")
    setNextService(machine?.next_service_h ?? "")
    setWidth(machine?.working_width_m ?? "")
    setWearParts(machine?.wear_parts ?? "")
    setBlockId(machine?.assigned_block_id ?? "")
    setPurchase(machine?.purchase_dzd ?? "")
    setPurchaseDate(machine?.purchase_date ?? "")
    if (machine === null) {
      setName("")
      setType("tractor")
      setStatus("ok")
      setEngineHours("")
      setReadingDate("")
    } else {
      setName(machine.name)
      setType(machine.type)
      setStatus(machine.status)
      setEngineHours(machine.engine_hours_reading ?? "")
      setReadingDate(machine.reading_date ?? "")
    }
    setErrors({})
    setFormError(null)
  }, [open, machine])

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (name.trim() === "") next.name = "team.machines.errors.nameRequired"
    const reading = optionalNumber(implement ? "" : engineHours, false)
    if (reading.bad) next.engine_hours_reading = "team.machines.errors.hoursInvalid"
    const service = optionalNumber(implement ? "" : nextService, false)
    if (service.bad) next.next_service_h = "team.machines.errors.hoursInvalid"
    const widthM = optionalNumber(implement ? width : "", true)
    if (widthM.bad) next.working_width_m = "team.machines.errors.widthInvalid"
    const price = optionalNumber(purchase, false)
    if (showPurchase && price.bad) next.purchase_dzd = "team.machines.errors.priceInvalid"
    setErrors(next)
    setFormError(null)
    if (Object.keys(next).length > 0) return

    setSaving(true)
    const payload = {
      name: name.trim(),
      type,
      status,
      category,
      // Implements have no engine: these stay empty for them (D-129).
      engine_hours_reading: reading.wire,
      reading_date: implement || readingDate.trim() === "" ? null : readingDate.trim(),
      fuel_type: implement || fuelType === "" ? null : fuelType,
      next_service_h: service.wire,
      working_width_m: widthM.wire,
      wear_parts: wearParts.trim() === "" ? null : wearParts.trim(),
      assigned_block_id: blockId === "" ? null : blockId,
      purchase_date: purchaseDate === "" ? null : purchaseDate,
      // A hidden amount is never sent, so saving cannot wipe it.
      ...(showPurchase ? { purchase_dzd: price.wire } : {}),
    }
    try {
      if (machine === null) {
        await apiSend<Machine>("POST", `/v1/farms/${farmId}/machines`, payload)
      } else {
        await apiSend<Machine>("PATCH", `/v1/machines/${machine.id}`, payload, {
          "If-Match": String(machine.version),
        })
      }
    } catch (error) {
      setSaving(false)
      const parsed = teamErrorState(error)
      setErrors(parsed.fields)
      setFormError(parsed.form)
      return
    }
    setSaving(false)
    onSaved()
    onOpenChange(false)
  }

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("nav.team")}
      title={t(machine === null ? "team.machines.addTitle" : "team.machines.editTitle")}
      footer={
        <div className="flex justify-end gap-2">
          <button type="button" className={outlineButton} onClick={() => onOpenChange(false)}>
            {t("journal.cancel")}
          </button>
          <button type="submit" form={FORM_ID} className={primaryButton} disabled={saving}>
            {t("journal.save")}
          </button>
        </div>
      }
    >
      <form
        id={FORM_ID}
        className="flex flex-col gap-4"
        onSubmit={(event) => void onSubmit(event)}
      >
        <label className="block">
          <FieldLabel label={t("team.machines.name")} tag="required" />
          <input
            className={inputClass}
            value={name}
            aria-invalid={errors.name !== undefined}
            onChange={(change) => setName(change.target.value)}
          />
          <FieldError message={errors.name} />
        </label>

        <ChoiceRow
          label={t("team.machines.category")}
          options={MACHINE_CATEGORIES.map((id) => ({ id, label: t(`team.machines.categories.${id}`) }))}
          value={category}
          onChange={(next) => {
            setCategory(next)
            if (machine === null && next === "implement" && type === "tractor") setType("other")
          }}
          error={errors.category}
          hint={implement ? t("team.machines.implementHint") : undefined}
        />
        <ChoiceRow
          label={t("team.machines.type")}
          options={MACHINE_TYPES.map((id) => ({ id, label: t(`team.machines.types.${id}`) }))}
          value={type}
          onChange={setType}
        />
        <ChoiceRow
          label={t("team.machines.status")}
          options={MACHINE_STATUSES.map((id) => ({ id, label: t(`team.machines.statuses.${id}`) }))}
          value={status}
          onChange={setStatus}
        />

        {implement ? (
          <label className="block">
            <FieldLabel label={`${t("team.machines.workingWidth")} (${UNIT_M})`} tag="optional" />
            <input
              className={inputClass}
              inputMode="decimal"
              dir="ltr"
              lang="en"
              value={width}
              aria-invalid={errors.working_width_m !== undefined}
              onChange={(change) => setWidth(change.target.value)}
            />
            <FieldError message={errors.working_width_m} />
          </label>
        ) : (
          <>
            <label className="block">
              <FieldLabel label={t("team.machines.engineHoursReading")} tag="optional" />
              <input
                className={inputClass}
                inputMode="decimal"
                dir="ltr"
                lang="en"
                value={engineHours}
                aria-invalid={errors.engine_hours_reading !== undefined}
                onChange={(change) => setEngineHours(change.target.value)}
              />
              <FieldError message={errors.engine_hours_reading} />
            </label>

            <label className="block">
              <FieldLabel label={t("team.machines.readingDate")} tag="optional" />
              <DateInput
                dir="ltr"
                lang="en"
                className={inputClass}
                value={readingDate}
                onChange={(change) => setReadingDate(change.target.value)}
              />
              <FieldError message={errors.reading_date} />
            </label>
            <label className="block">
              <FieldLabel label={t("team.machines.fuelType")} tag="optional" />
              <select
                className={inputClass}
                value={fuelType}
                onChange={(change) => setFuelType(change.target.value as FuelType | "")}
              >
                <option value="">{t("common.missing")}</option>
                {FUEL_TYPES.map((item) => (
                  <option key={item} value={item}>
                    {t(`team.machines.fuelTypes.${item}`)}
                  </option>
                ))}
              </select>
              <FieldError message={errors.fuel_type} />
            </label>
            <label className="block">
              <FieldLabel label={`${t("team.machines.nextService")} (${UNIT_HOURS})`} tag="optional" />
              <input
                className={inputClass}
                inputMode="decimal"
                dir="ltr"
                lang="en"
                value={nextService}
                aria-invalid={errors.next_service_h !== undefined}
                onChange={(change) => setNextService(change.target.value)}
              />
              <FieldError message={errors.next_service_h} />
            </label>
          </>
        )}

        <label className="block">
          <FieldLabel label={t("team.machines.wearParts")} tag="optional" />
          <textarea
            className={`${inputClass} h-20 py-2`}
            maxLength={2000}
            value={wearParts}
            onChange={(change) => setWearParts(change.target.value)}
          />
        </label>
        {blocksQuery.data !== undefined ? (
          <label className="block">
            <FieldLabel label={t("team.machines.assignedBlock")} tag="optional" />
            <select
              className={inputClass}
              value={blockId}
              onChange={(change) => setBlockId(change.target.value)}
            >
              <option value="">{t("team.machines.noBlock")}</option>
              {blocksQuery.data.map((block) => (
                <option key={block.id} value={block.id}>
                  {block.name}
                </option>
              ))}
            </select>
            <FieldError message={errors.assigned_block_id} />
          </label>
        ) : null}
        {showPurchase ? (
          <label className="block">
            <FieldLabel label={`${t("team.machines.purchasePrice")} (${t("common.dzd")})`} tag="optional" />
            <input
              className={inputClass}
              inputMode="decimal"
              dir="ltr"
              lang="en"
              value={purchase}
              aria-invalid={errors.purchase_dzd !== undefined}
              onChange={(change) => setPurchase(change.target.value)}
            />
            <FieldError message={errors.purchase_dzd} />
          </label>
        ) : null}
        <label className="block">
          <FieldLabel label={t("team.machines.purchaseDate")} tag="optional" />
          <DateInput
            dir="ltr"
            lang="en"
            className={inputClass}
            value={purchaseDate}
            onChange={(change) => setPurchaseDate(change.target.value)}
          />
        </label>

        {formError !== null ? <FieldError message={formError} /> : null}
      </form>
    </Drawer>
  )
}
