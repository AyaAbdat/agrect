import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { UNIT_HA } from "../../lib/units"
import { cn } from "../../lib/utils"
import type { BlockDetail, CatalogCrop, CatalogVariety } from "../blocks/types"
import { activeLang, localizedName } from "../blocks/types"
import { GroupPlantingFields } from "../blocks/planting/GroupPlantingFields"
import {
  groupErrors,
  groupPayload,
  initialGroupValues,
  serverGroupErrors,
  valuesForGroup,
} from "../blocks/planting/groupValues"
import { errorMessages } from "./api"
import type { StepProps } from "./PivotWizardPage"
import { Field, StepFooter, Tag, cardClass, inputClass, optionalPositive, useNumber } from "./ui"

const OTHER = "other"

/**
 * Step 4: crop, variety and the planting fields of the crop's group (D-134), plus the block's
 * cropped area. Crop + year (typed, or taken from the date) make the pivot block's planting
 * ready (D-127).
 */
export function SowingStep({ block, reason, goNext, goBack }: StepProps) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const num = useNumber()
  const planting = block.plantings[0]
  const [cropId, setCropId] = useState(block.crop?.id ?? "")
  const [variety, setVariety] = useState(
    planting?.variety_id ?? (planting?.variety_text ? OTHER : ""),
  )
  const [varietyText, setVarietyText] = useState(planting?.variety_text ?? "")
  const [values, setValues] = useState(() => initialGroupValues(planting, block.crop?.group ?? null))
  const [netArea, setNetArea] = useState(block.net_area_ha ?? "")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const cropsQuery = useQuery({
    queryKey: ["catalog", "crops"],
    queryFn: () => apiGet<CatalogCrop[]>("/v1/catalog/crops"),
  })
  const varietiesQuery = useQuery({
    queryKey: ["catalog", "varieties", cropId],
    queryFn: () => apiGet<CatalogVariety[]>(`/v1/catalog/crops/${cropId}/varieties`),
    enabled: cropId !== "",
  })

  const group =
    cropsQuery.data?.find((crop) => crop.id === cropId)?.group ??
    (block.crop?.id === cropId ? block.crop.group : null)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (cropId === "") next.crop_id = "pivots.errors.cropRequired"
    if (group !== null) Object.assign(next, groupErrors(group, values, { yearRequired: true }))
    const area = optionalPositive(netArea)
    if (area.error !== null || area.wire === null) {
      next.net_area_ha = area.error ?? "pivots.errors.netAreaRequired"
    }
    if (variety === OTHER && varietyText.trim() === "") next.variety = "pivots.errors.varietyText"
    if (block.status === "complete" && reason.trim() === "") next.reason = "pivots.errors.reasonRequired"
    setErrors(next)
    setGeneral(next.reason ?? null)
    if (Object.keys(next).length > 0 || group === null) return
    const reasonBody = block.status === "complete" ? { reason: reason.trim() } : {}
    setBusy(true)
    try {
      let saved = await apiSend<BlockDetail>(
        "PATCH",
        `/v1/blocks/${block.id}`,
        {
          crop_id: cropId,
          net_area_ha: area.wire,
          // A training system belongs to the previous crop (as in the drip wizard).
          ...(cropId === block.crop?.id ? {} : { training_system_id: null, training_other: null }),
          ...reasonBody,
        },
        { "If-Match": String(block.version) },
      )
      saved = await apiSend<BlockDetail>(
        "PUT",
        `/v1/blocks/${block.id}/plantings`,
        {
          plantings: [
            {
              variety_id: variety !== "" && variety !== OTHER ? variety : null,
              variety_text: variety === OTHER ? varietyText.trim() : null,
              ...groupPayload(group, values),
            },
          ],
          ...reasonBody,
        },
        { "If-Match": String(saved.version) },
      )
      queryClient.setQueryData(["block", saved.id], saved)
      await queryClient.invalidateQueries({ queryKey: ["blocks", currentFarmId] })
      goNext()
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors({
        ...Object.fromEntries(
          Object.entries(messages.fields).map(([field, key]) => [field.replace(/^plantings\.0\./, ""), key]),
        ),
        ...(caught instanceof ApiError ? serverGroupErrors(caught.fields) : {}),
      })
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  const crops = cropsQuery.data ?? []
  const varieties = varietiesQuery.data ?? []
  return (
    <form className={cardClass} onSubmit={(event) => void submit(event)} noValidate>
      <fieldset className="min-w-0">
        <legend className="mb-1.5 text-[13px] font-semibold">{t("pivots.sowing.crop")}</legend>
        {cropsQuery.isPending ? <p className="text-[13px] text-mut">{t("common.loading")}</p> : null}
        {cropsQuery.isError ? (
          <button type="button" className="min-h-11 text-[13px] text-pri underline" onClick={() => void cropsQuery.refetch()}>
            {t("common.retry")}
          </button>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {crops.map((crop) => (
            <button
              key={crop.id}
              type="button"
              aria-pressed={cropId === crop.id}
              onClick={() => {
                setCropId(crop.id)
                setVariety("")
                if (crop.group !== group) {
                  setValues((current) =>
                    valuesForGroup(current, crop.group, planting, block.crop?.group ?? null),
                  )
                }
              }}
              className={cn(
                "inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold",
                cropId === crop.id ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white",
              )}
            >
              {localizedName(crop.name, lang)}
            </button>
          ))}
        </div>
        {errors.crop_id ? (
          <p role="alert" className="mt-1 text-[12px] text-red">
            {t(errors.crop_id)}
          </p>
        ) : null}
      </fieldset>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <Field label={t("pivots.sowing.variety")} tag="optional" error={errors.variety ?? errors.variety_id}>
          <select
            className={inputClass}
            value={variety}
            disabled={cropId === "" || varietiesQuery.isPending}
            onChange={(event) => setVariety(event.target.value)}
          >
            <option value="">
              {cropId !== "" && varietiesQuery.isPending ? t("common.loading") : t("blocks.choose")}
            </option>
            {varieties.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
            <option value={OTHER}>{t("blocks.varietyOther")}</option>
          </select>
        </Field>
        {variety === OTHER ? (
          <Field label={t("pivots.sowing.varietyName")} tag="required">
            <input className={inputClass} maxLength={255} value={varietyText} onChange={(event) => setVarietyText(event.target.value)} />
          </Field>
        ) : null}
        <Field label={t("pivots.sowing.netArea")} unit={UNIT_HA} tag="required" error={errors.net_area_ha}>
          <input className={inputClass} inputMode="decimal" value={netArea} onChange={(event) => setNetArea(event.target.value)} />
        </Field>
      </div>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-[12px] text-mut">
        {t("pivots.sowing.grossArea", { area: num(block.gross_area_ha, 2), unit: UNIT_HA })}
        <Tag kind="calculated" />
      </p>
      <div className="mt-4 border-t border-line pt-4">
        {group === null ? (
          <p className="text-[13px] text-mut">{t("blocks.group.chooseCrop")}</p>
        ) : (
          <GroupPlantingFields
            group={group}
            values={values}
            errors={errors}
            yearRequired
            onChange={(changes) => setValues((current) => ({ ...current, ...changes }))}
          />
        )}
      </div>
      <StepFooter onBack={goBack} busy={busy} general={general} />
    </form>
  )
}
