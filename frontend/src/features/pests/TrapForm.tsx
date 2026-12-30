import { useState } from "react"
import { useTranslation } from "react-i18next"
import type { GeoPolygon } from "../../components/map/geometry"
import { SatelliteMap, type MarkerPosition } from "../../components/map/SatelliteMap"
import { ApiError, apiSend } from "../../lib/api"
import { decimalInput, isDecimal, wireDecimal } from "../weather/format"
import { ChoiceChip, FieldError, FieldLabel, cardClass, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import { KINDS, type Trap, type TrapDetail, type TrapKind } from "./types"
import { DateInput } from "../../components/DateInput"

export function TrapForm({
  blockId,
  blockName,
  outline,
  trap,
  onSaved,
  onDeleted,
  onClose,
}: {
  blockId: string
  blockName: string
  outline: GeoPolygon | null
  trap: Trap | null
  onSaved: (saved: TrapDetail) => void
  onDeleted?: () => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(trap?.name ?? "")
  const [pest, setPest] = useState(trap?.pest ?? "")
  const [kind, setKind] = useState<TrapKind>(trap?.kind ?? "pheromone")
  const [threshold, setThreshold] = useState(decimalInput(trap?.threshold))
  const [point, setPoint] = useState<MarkerPosition | null>(
    trap?.lat != null && trap.lon != null ? { lat: Number(trap.lat), lon: Number(trap.lon) } : null,
  )
  const [lure, setLure] = useState(trap?.lure_replaced_on ?? "")
  const [notes, setNotes] = useState(trap?.notes ?? "")
  const [active, setActive] = useState(trap?.active ?? true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)

  async function submit() {
    const found: Record<string, string> = {}
    if (name.trim() === "") found.name = "trap.name_required"
    if (pest.trim() === "") found.pest = "trap.pest_required"
    if (threshold.trim() !== "" && !isDecimal(threshold)) found.threshold = "pests.errors.number"
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    const body = {
      name: name.trim(),
      pest: pest.trim(),
      kind,
      threshold: threshold.trim() === "" ? null : wireDecimal(threshold),
      lat: point === null ? null : point.lat.toFixed(6),
      lon: point === null ? null : point.lon.toFixed(6),
      lure_replaced_on: lure === "" ? null : lure,
      notes: notes.trim() === "" ? null : notes.trim(),
      ...(trap === null ? {} : { active }),
    }
    try {
      const saved =
        trap === null
          ? await apiSend<TrapDetail>("POST", `/v1/blocks/${blockId}/traps`, body)
          : await apiSend<TrapDetail>("PATCH", `/v1/blocks/${blockId}/traps/${trap.id}`, body, {
              "If-Match": String(trap.version),
            })
      onSaved(saved)
      onClose()
    } catch (err: unknown) {
      if (err instanceof ApiError && err.fields !== undefined && err.fields !== null) {
        setErrors(err.fields as Record<string, string>)
      } else if (err instanceof ApiError && err.status === 409) {
        setErrors({ form: "pests.errors.conflict" })
      } else {
        setErrors({ form: "pests.errors.save" })
      }
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (trap === null) return
    setSaving(true)
    try {
      await apiSend("DELETE", `/v1/blocks/${blockId}/traps/${trap.id}`, undefined, {
        "If-Match": String(trap.version),
      })
      onDeleted?.()
      onClose()
    } catch {
      setErrors({ form: "pests.errors.save" })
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
      <div>
        <FieldLabel label={t("pests.fields.name")} tag="required" />
        <input className={fieldClass} value={name} onChange={(e) => setName(e.target.value)} />
        <FieldError message={errors.name} />
      </div>
      <div>
        <FieldLabel label={t("pests.fields.pest")} tag="required" />
        <input className={fieldClass} value={pest} onChange={(e) => setPest(e.target.value)} />
        <FieldError message={errors.pest} />
      </div>
      <div>
        <FieldLabel label={t("pests.fields.kind")} />
        <div className="flex flex-wrap gap-2">
          {KINDS.map((item) => (
            <ChoiceChip key={item} selected={kind === item} onClick={() => setKind(item)}>
              {t(`pests.kinds.${item}`)}
            </ChoiceChip>
          ))}
        </div>
      </div>
      <div>
        <FieldLabel label={t("pests.fields.threshold")} tag="optional" />
        <input
          className={fieldClass}
          inputMode="decimal"
          dir="ltr"
          value={threshold}
          onChange={(e) => setThreshold(e.target.value)}
        />
        <p className="mt-1 text-[12px] text-mut">{t("pests.thresholdHint")}</p>
        <FieldError message={errors.threshold} />
      </div>
      <div>
        <FieldLabel label={t("pests.fields.location")} tag="optional" />
        <div className={`${cardClass} p-0! overflow-hidden`}>
          <SatelliteMap
            height={220}
            blocks={[{ id: blockId, name: blockName, outline }]}
            fitTo={outline}
            points={
              point === null
                ? []
                : [{ id: "new", lat: point.lat, lon: point.lon, color: "#1F4D3A", label: name || "—" }]
            }
            onMapClick={setPoint}
          />
        </div>
        <div className="mt-1 flex items-center justify-between text-[12px] text-mut">
          <span>{t("pests.locationHint")}</span>
          {point !== null ? (
            <button type="button" className="font-semibold text-pri" onClick={() => setPoint(null)}>
              {t("pests.clearLocation")}
            </button>
          ) : null}
        </div>
        <FieldError message={errors.lat} />
      </div>
      <div>
        <FieldLabel label={t("pests.fields.lure")} tag="optional" />
        <DateInput className={fieldClass} value={lure} onChange={(e) => setLure(e.target.value)} />
        <FieldError message={errors.lure_replaced_on} />
      </div>
      <div>
        <FieldLabel label={t("pests.fields.notes")} tag="optional" />
        <textarea className={`${fieldClass} h-20 py-2`} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {trap !== null ? (
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
          {t("pests.fields.active")}
        </label>
      ) : null}
      <FieldError message={errors.form} />
      <div className="flex items-center justify-between gap-2">
        {trap !== null ? (
          <button type="button" className="text-[13px] font-semibold text-red" disabled={saving} onClick={() => void remove()}>
            {t("pests.delete")}
          </button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <button type="button" className={outlineBtn} onClick={onClose}>
            {t("pests.cancel")}
          </button>
          <button type="submit" className={primaryBtn} disabled={saving}>
            {t("pests.save")}
          </button>
        </div>
      </div>
    </form>
  )
}
