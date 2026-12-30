import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { Drawer } from "../../components/Drawer"
import type { GeoPolygon, MapGeometry } from "../../components/map/geometry"
import { SatelliteMap, type MapBlock } from "../../components/map/SatelliteMap"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang, localizedName, type BlockDetail } from "../blocks/types"
import { useWaterLeftNow } from "../soilwater/waterLeft"
import { readBlockStages } from "../stages/load"
import type { FarmClock } from "../soilwater/types"
import { asNumber, farmToday } from "../weather/format"
import {
  ChoiceChip,
  FieldError,
  FieldLabel,
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { useCropSeason } from "../seasons/seasons"

type Layer = "layout" | "pests" | "weeds" | "soil_water" | "stage"
type PatchStatus = "infested" | "controlled" | "partial" | "not_controlled"
type Patch = {
  id: string
  status: PatchStatus
  geometry: GeoPolygon
  area_ha: string
  observed_on: string
  notes: string | null
  version: number
}
type PatchList = {
  summary: { infested_ha: string; controlled_ha: string; partial_ha: string; not_controlled_ha: string }
  patches: Patch[]
}

const STATUSES: PatchStatus[] = ["infested", "controlled", "partial", "not_controlled"]
const STATUS_COLORS: Record<PatchStatus, string> = {
  infested: "#DC2626",
  partial: "#D97706",
  not_controlled: "#7C3AED",
  controlled: "#16A34A",
}
const WATER_COLORS = { ok: "#16A34A", irrigate_soon: "#D97706", no_data: "#9CA3AF" }

export function MapsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId = "" } = useParams()
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const [layer, setLayer] = useState<Layer>("layout")
  const [drawing, setDrawing] = useState(false)
  const [drawKey, setDrawKey] = useState(0)
  const [pending, setPending] = useState<GeoPolygon | null>(null)
  const [status, setStatus] = useState<PatchStatus>("infested")
  const [notes, setNotes] = useState("")
  const [error, setError] = useState<string | undefined>()
  const [saving, setSaving] = useState(false)

  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== "",
  })
  const patchesQuery = useQuery({
    queryKey: ["map-patches", blockId, "weeds"],
    queryFn: () => apiGet<PatchList>(`/v1/blocks/${blockId}/map-patches?layer=weeds`),
    enabled: blockId !== "" && layer === "weeds",
  })
  const water = useWaterLeftNow(layer === "soil_water" ? blockId : undefined)
  const farmQuery = useQuery({
    queryKey: ["farm", currentFarmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${currentFarmId}`),
    enabled: currentFarmId !== null,
  })
  // Growth stage layer: the season today falls in for the block's crop (D-142).
  const year = useCropSeason(
    currentFarmId,
    blockQuery.data?.crop?.id,
    farmQuery.data === undefined || !blockQuery.isSuccess ? null : farmToday(farmQuery.data.timezone),
  )
  const stagesQuery = useQuery({
    queryKey: ["block-stages", blockId, year],
    queryFn: () => readBlockStages(blockId, year ?? 0),
    enabled: layer === "stage" && year !== null,
  })

  if (blockQuery.isPending) return <PageSkeleton />
  if (blockQuery.isError) return <LoadError onRetry={() => void blockQuery.refetch()} />
  const block = blockQuery.data

  const waterStatus = water.row?.status ?? "no_data"
  const outlineColor =
    layer === "soil_water" ? WATER_COLORS[waterStatus] : layer === "stage" ? "#2563EB" : undefined
  const shapes: MapBlock[] = [{ id: block.id, name: block.name, outline: block.outline, color: outlineColor }]
  if (layer === "weeds") {
    for (const patch of patchesQuery.data?.patches ?? []) {
      shapes.push({
        id: patch.id,
        name: `${t(`maps.status.${patch.status}`)} · ${formatNumber(asNumber(patch.area_ha), 2, lang)} ha`,
        outline: patch.geometry,
        color: STATUS_COLORS[patch.status],
      })
    }
  }

  async function savePatch() {
    if (pending === null) return
    setSaving(true)
    setError(undefined)
    try {
      await apiSend("POST", `/v1/blocks/${blockId}/map-patches`, {
        layer: "weeds",
        status,
        geometry: pending,
        notes: notes.trim() === "" ? null : notes.trim(),
      })
      setPending(null)
      setNotes("")
      setDrawing(false)
      void queryClient.invalidateQueries({ queryKey: ["map-patches", blockId] })
    } catch (err: unknown) {
      setError(
        err instanceof ApiError && err.fields.geometry !== undefined
          ? "maps.errors.polygon"
          : "maps.errors.save",
      )
    } finally {
      setSaving(false)
    }
  }

  async function setPatchStatus(patch: Patch, next: PatchStatus) {
    try {
      await apiSend("PATCH", `/v1/blocks/${blockId}/map-patches/${patch.id}`, { status: next }, {
        "If-Match": String(patch.version),
      })
    } finally {
      void queryClient.invalidateQueries({ queryKey: ["map-patches", blockId] })
    }
  }

  async function removePatch(patch: Patch) {
    try {
      await apiSend("DELETE", `/v1/blocks/${blockId}/map-patches/${patch.id}`, undefined, {
        "If-Match": String(patch.version),
      })
    } finally {
      void queryClient.invalidateQueries({ queryKey: ["map-patches", blockId] })
    }
  }

  const ha = (value: string | undefined) =>
    value === undefined ? "—" : formatNumber(asNumber(value), 2, lang)
  const layers: { id: Layer; phase2?: boolean }[] = [
    { id: "layout" },
    { id: "pests", phase2: true },
    { id: "weeds" },
    { id: "soil_water" },
    { id: "stage" },
  ]
  const currentStage = stagesQuery.data?.today.current_stage ?? null

  return (
    <div className="flex flex-col gap-4">
      <PageHeader crumb={`${t("nav.blocks")} › ${block.name}`} title={t("maps.title")} sub={t("maps.sub")} />
      <div className="flex flex-wrap gap-2">
        {layers.map((item) => (
          <ChoiceChip
            key={item.id}
            selected={layer === item.id}
            disabled={item.phase2}
            badge={item.phase2 ? t("common.phase2") : undefined}
            onClick={item.phase2 ? undefined : () => {
              setLayer(item.id)
              setDrawing(false)
              setPending(null)
            }}
          >
            {t(`maps.layers.${item.id}`)}
          </ChoiceChip>
        ))}
      </div>

      <div className="grid grid-cols-[1fr_300px] gap-4">
        <section className={cardClass}>
          {layer === "weeds" ? (
            <div className="mb-3 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                className={drawing ? primaryBtn : outlineBtn}
                onClick={() => {
                  setDrawing(!drawing)
                  setPending(null)
                  setDrawKey((key) => key + 1)
                }}
              >
                {drawing ? t("maps.cancelDraw") : t("maps.drawPatch")}
              </button>
              <span className="inline-flex h-9 items-center gap-2 rounded-full border border-line bg-[#F3F5F3] px-4 text-[13px] font-semibold text-mut">
                {t("maps.importDrone")}
                <span className="rounded-full bg-[#E5E7EB] px-1.5 py-0.5 text-[12px]">{t("common.phase2")}</span>
              </span>
            </div>
          ) : null}
          {block.outline === null ? (
            <div className="flex h-[480px] flex-col items-center justify-center gap-2 text-center">
              <p className="font-bold">{t("maps.noOutline")}</p>
              <Link to={`/blocks/${block.id}/setup`} className={outlineBtn}>
                {t("maps.openSetup")}
              </Link>
            </div>
          ) : (
            <SatelliteMap
              key={`${layer}-${drawKey}`}
              height={480}
              blocks={shapes}
              showFarmBorder
              fitTo={block.outline}
              drawing={drawing}
              initial={drawing ? { outline: null, row_line: null } : undefined}
              onChange={(value: MapGeometry) => {
                if (value.outline !== null) setPending(value.outline)
              }}
            />
          )}
        </section>

        <aside className={cardClass}>
          {layer === "weeds" ? (
            <>
              <h2 className="mb-3 text-[15px] font-bold">{t("maps.weedPatches")}</h2>
              <div className="grid grid-cols-2 gap-2">
                {STATUSES.map((key) => (
                  <div key={key} className="rounded-xl bg-[#F9FAFB] p-2.5">
                    <p className="flex items-center gap-1.5 text-[12px] text-mut">
                      <span className="size-2 rounded-full" style={{ backgroundColor: STATUS_COLORS[key] }} />
                      {t(`maps.status.${key}`)}
                    </p>
                    <p className="text-[15px] font-bold" dir="ltr">
                      {ha(patchesQuery.data?.summary[`${key}_ha` as keyof PatchList["summary"]])}{" "}
                      <span className="text-[12px] font-normal text-mut">ha</span>
                    </p>
                  </div>
                ))}
              </div>
              {(patchesQuery.data?.patches ?? []).length === 0 ? (
                <p className="mt-3 text-[13px] text-mut">{t("maps.noPatches")}</p>
              ) : (
                <ul className="mt-3 flex flex-col gap-2 text-[12px]">
                  {(patchesQuery.data?.patches ?? []).map((patch) => (
                    <li key={patch.id} className="rounded-xl border border-line p-2">
                      <p className="font-semibold" dir="ltr">
                        {ha(patch.area_ha)} ha
                      </p>
                      {patch.notes !== null ? <p className="text-mut">{patch.notes}</p> : null}
                      <select
                        className={`${fieldClass} mt-1 h-8`}
                        value={patch.status}
                        onChange={(e) => void setPatchStatus(patch, e.target.value as PatchStatus)}
                      >
                        {STATUSES.map((key) => (
                          <option key={key} value={key}>
                            {t(`maps.status.${key}`)}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        className="mt-1 text-[12px] font-semibold text-red hover:underline"
                        onClick={() => void removePatch(patch)}
                      >
                        {t("people.delete")}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <Link to={`/blocks/${block.id}/journal?new=herbicide`} className={`mt-3 inline-flex items-center ${outlineBtn}`}>
                {t("maps.planControl")}
              </Link>
            </>
          ) : layer === "soil_water" ? (
            <>
              <h2 className="mb-2 text-[15px] font-bold">{t("maps.layers.soil_water")}</h2>
              <p className="flex items-center gap-2 text-[13px]">
                <span className="size-3 rounded-full" style={{ backgroundColor: WATER_COLORS[waterStatus] }} />
                {t(`maps.water.${waterStatus}`)}
              </p>
              <p className="mt-2 text-[13px]" dir="ltr">
                {water.row?.water_left_mm == null ? "—" : `${formatNumber(asNumber(water.row.water_left_mm), 1, lang)} mm`}
              </p>
              <Link to={`/blocks/${block.id}/soil-water`} className={`mt-3 inline-flex items-center ${outlineBtn}`}>
                {t("maps.openSoilWater")}
              </Link>
            </>
          ) : layer === "stage" ? (
            <>
              <h2 className="mb-2 text-[15px] font-bold">{t("maps.layers.stage")}</h2>
              <p className="text-[13px]">
                {currentStage === null ? t("common.missing") : localizedName(currentStage.name, lang)}
              </p>
              <Link to={`/blocks/${block.id}/stages`} className={`mt-3 inline-flex items-center ${outlineBtn}`}>
                {t("maps.openStages")}
              </Link>
            </>
          ) : (
            <>
              <h2 className="mb-2 text-[15px] font-bold">{t("maps.layers.layout")}</h2>
              <dl className="grid grid-cols-2 gap-y-1.5 text-[13px]">
                <dt className="text-mut">{t("maps.grossArea")}</dt>
                <dd dir="ltr">{block.gross_area_ha === null ? "—" : `${ha(block.gross_area_ha)} ha`}</dd>
                <dt className="text-mut">{t("maps.netArea")}</dt>
                <dd dir="ltr">{block.net_area_ha === null ? "—" : `${ha(block.net_area_ha)} ha`}</dd>
              </dl>
            </>
          )}
        </aside>
      </div>

      <Drawer
        open={pending !== null}
        onOpenChange={(open) => {
          if (!open) setPending(null)
        }}
        crumb={block.name}
        title={t("maps.newPatch")}
      >
        <div className="flex flex-col gap-4">
          <div>
            <FieldLabel label={t("maps.statusLabel")} tag="required" />
            <div className="flex flex-wrap gap-2">
              {STATUSES.map((key) => (
                <ChoiceChip key={key} selected={status === key} onClick={() => setStatus(key)}>
                  {t(`maps.status.${key}`)}
                </ChoiceChip>
              ))}
            </div>
          </div>
          <label className="block">
            <FieldLabel label={t("maps.notes")} tag="optional" />
            <input className={fieldClass} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
          <FieldError message={error} />
          <div className="flex justify-end gap-2">
            <button type="button" className={outlineBtn} onClick={() => setPending(null)}>
              {t("plans.cancel")}
            </button>
            <button type="button" className={primaryBtn} disabled={saving} onClick={() => void savePatch()}>
              {saving ? t("plans.saving") : t("plans.save")}
            </button>
          </div>
        </div>
      </Drawer>
    </div>
  )
}
