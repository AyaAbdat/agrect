import { useQueryClient } from "@tanstack/react-query"
import { LocateFixed } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router"
import { useAuth } from "../../app/auth"
import { SatelliteMap, type MapPoint } from "../../components/map/SatelliteMap"
import { apiSend } from "../../lib/api"
import { UNIT_HA, UNIT_M } from "../../lib/units"
import { cn } from "../../lib/utils"
import type { BlockDetail } from "../blocks/types"
import { errorMessages } from "./api"
import {
  Field,
  StepFooter,
  Tag,
  cardClass,
  coordinate,
  inputClass,
  outlineButton,
  useNumber,
} from "./ui"

type Point = { lat: string; lon: string }
type Target = "center" | "edge"

const EMPTY: Point = { lat: "", lon: "" }

function useWide(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches
}

/** Step 1: center and one edge point (typed or tapped); radius and area come from the server. */
export function CircleStep({
  block,
  reason,
  goBack,
}: {
  block: BlockDetail | null
  reason: string
  goBack: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const num = useNumber()
  const wide = useWide()
  const [name, setName] = useState(block?.name ?? "")
  const [center, setCenter] = useState<Point>(block?.center ?? EMPTY)
  const [edge, setEdge] = useState<Point>(EMPTY)
  const [target, setTarget] = useState<Target>(block?.center ? "edge" : "center")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [locating, setLocating] = useState(false)

  const centerChanged =
    block?.center === null ||
    block?.center === undefined ||
    center.lat !== block.center.lat ||
    center.lon !== block.center.lon
  const edgeGiven = edge.lat.trim() !== "" || edge.lon.trim() !== ""

  function place(lat: number, lon: number) {
    const point = { lat: lat.toFixed(6), lon: lon.toFixed(6) }
    if (target === "center") {
      setCenter(point)
      setTarget("edge")
    } else {
      setEdge(point)
    }
    setErrors({})
  }

  function locate() {
    if (!("geolocation" in navigator)) {
      setGeneral("pivots.errors.noGeolocation")
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false)
        setCenter({
          lat: position.coords.latitude.toFixed(6),
          lon: position.coords.longitude.toFixed(6),
        })
        setTarget("edge")
      },
      () => {
        setLocating(false)
        setGeneral("pivots.errors.locationFailed")
      },
      { enableHighAccuracy: true, timeout: 20000 },
    )
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (name.trim() === "") next.name = "blocks.errors.nameRequired"
    const redraw = block === null || centerChanged || edgeGiven
    const lat = coordinate(center.lat, 90)
    const lon = coordinate(center.lon, 180)
    const edgeLat = coordinate(edge.lat, 90)
    const edgeLon = coordinate(edge.lon, 180)
    if (redraw) {
      if (lat === null || lon === null) next.center = "pivots.errors.centerRequired"
      if (edgeLat === null || edgeLon === null) next.edge = "pivots.errors.edgeRequired"
    }
    if (block?.status === "complete" && reason.trim() === "") next.reason = "pivots.errors.reasonRequired"
    setErrors(next)
    setGeneral(next.reason ?? null)
    if (Object.keys(next).length > 0) return
    const circle = redraw
      ? { center: { lat, lon }, edge: { lat: edgeLat, lon: edgeLon } }
      : {}
    if (block !== null && !redraw && name.trim() === block.name) {
      // Nothing changed: no write, no new version.
      void navigate(`/blocks/${block.id}/pivot-setup?step=2`)
      return
    }
    setBusy(true)
    try {
      let saved: BlockDetail
      if (block === null) {
        saved = await apiSend<BlockDetail>("POST", `/v1/farms/${currentFarmId}/blocks`, {
          name: name.trim(),
          shape: "circle",
          irrigation_kind: "pivot",
          ...circle,
        })
      } else {
        saved = await apiSend<BlockDetail>(
          "PATCH",
          `/v1/blocks/${block.id}`,
          {
            name: name.trim(),
            ...circle,
            ...(block.status === "complete" ? { reason: reason.trim() } : {}),
          },
          { "If-Match": String(block.version) },
        )
      }
      queryClient.setQueryData(["block", saved.id], saved)
      await queryClient.invalidateQueries({ queryKey: ["blocks", currentFarmId] })
      void navigate(`/blocks/${saved.id}/pivot-setup?step=${block === null ? 1 : 2}`)
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general ?? messages.fields.reason ?? null)
    } finally {
      setBusy(false)
    }
  }

  const points: MapPoint[] = []
  const centerLat = Number(center.lat)
  const centerLon = Number(center.lon)
  if (coordinate(center.lat, 90) !== null && coordinate(center.lon, 180) !== null) {
    points.push({ id: "center", lat: centerLat, lon: centerLon, color: "#1B4332", label: t("pivots.circle.center") })
  }
  if (coordinate(edge.lat, 90) !== null && coordinate(edge.lon, 180) !== null) {
    points.push({ id: "edge", lat: Number(edge.lat), lon: Number(edge.lon), color: "#FFFFFF", label: t("pivots.circle.edge") })
  }
  const saved = block !== null && block.radius_m !== null

  return (
    <form className="flex flex-col gap-4 lg:flex-row lg:items-start" onSubmit={(event) => void submit(event)} noValidate>
      <section className={cn(cardClass, "min-w-0 lg:w-[360px] lg:shrink-0")}>
        <Field label={t("pivots.circle.name")} tag="required" error={errors.name}>
          <input
            className={inputClass}
            value={name}
            maxLength={255}
            autoComplete="off"
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <PointFields
          title={t("pivots.circle.center")}
          point={center}
          onChange={setCenter}
          error={errors.center}
          active={target === "center"}
          onActivate={() => setTarget("center")}
        />
        <button
          type="button"
          className={cn(outlineButton, "mt-2 w-full gap-2")}
          disabled={locating}
          onClick={locate}
        >
          <LocateFixed className="size-4" aria-hidden="true" />
          {locating ? t("pivots.circle.locating") : t("pivots.circle.useMyPosition")}
        </button>
        <PointFields
          title={t("pivots.circle.edge")}
          point={edge}
          onChange={setEdge}
          error={errors.edge}
          active={target === "edge"}
          onActivate={() => setTarget("edge")}
        />
        {block !== null && !edgeGiven ? (
          <p className="mt-1 text-[12px] text-mut">{t("pivots.circle.edgeKeep")}</p>
        ) : null}
        <div className="mt-4 grid grid-cols-2 gap-2">
          <Measure label={t("pivots.circle.radius")} value={saved ? `${num(block.radius_m, 0)} ${UNIT_M}` : null} />
          <Measure label={t("pivots.circle.area")} value={saved ? `${num(block.gross_area_ha, 2)} ${UNIT_HA}` : null} />
        </div>
        {!saved ? <p className="mt-2 text-[12px] text-mut">{t("pivots.circle.measureHint")}</p> : null}
        <StepFooter
          onBack={goBack}
          busy={busy}
          general={general}
          nextLabel={block === null ? t("pivots.circle.measure") : undefined}
        />
      </section>
      <section className={cn(cardClass, "min-w-0 flex-1 p-2")}>
        <SatelliteMap
          height={wide ? 520 : 320}
          blocks={block?.outline ? [{ id: block.id, name: block.name, outline: block.outline }] : []}
          fitTo={block?.outline ?? null}
          points={points}
          onMapClick={(position) => place(position.lat, position.lon)}
        />
        <p className="mt-2 px-2 text-[12px] text-mut">
          {target === "center" ? t("pivots.circle.tapCenter") : t("pivots.circle.tapEdge")}
        </p>
      </section>
    </form>
  )
}

function Measure({ label, value }: { label: string; value: string | null }) {
  const { t } = useTranslation()
  return (
    <div className="rounded-xl border border-[#C7D2C9] bg-[#F4F7F4] px-3 py-2">
      <p className="text-[16px] font-bold">{value ?? t("common.missing")}</p>
      <p className="flex items-center justify-between gap-1 text-[12px] text-mut">
        {label}
        {value !== null ? <Tag kind="calculated" /> : null}
      </p>
    </div>
  )
}

function PointFields({
  title,
  point,
  onChange,
  error,
  active,
  onActivate,
}: {
  title: string
  point: Point
  onChange: (point: Point) => void
  error?: string
  active: boolean
  onActivate: () => void
}) {
  const { t } = useTranslation()
  return (
    <fieldset className="mt-4">
      <legend className="flex w-full items-center justify-between gap-2">
        <span className="text-[14px] font-bold">{title}</span>
        <button
          type="button"
          aria-pressed={active}
          className={cn(
            "min-h-11 rounded-full px-3 text-[12px] font-semibold",
            active ? "bg-mint text-pri" : "text-mut underline",
          )}
          onClick={onActivate}
        >
          {active ? t("pivots.circle.tapping") : t("pivots.circle.tapHere")}
        </button>
      </legend>
      <div className="mt-1 grid grid-cols-2 gap-2">
        <Field label={t("pivots.circle.lat")}>
          <input
            className={inputClass}
            inputMode="decimal"
            dir="ltr"
            value={point.lat}
            onChange={(event) => onChange({ ...point, lat: event.target.value })}
          />
        </Field>
        <Field label={t("pivots.circle.lon")}>
          <input
            className={inputClass}
            inputMode="decimal"
            dir="ltr"
            value={point.lon}
            onChange={(event) => onChange({ ...point, lon: event.target.value })}
          />
        </Field>
      </div>
      {error !== undefined ? (
        <p role="alert" className="mt-1 text-[12px] text-red">
          {t(error)}
        </p>
      ) : null}
    </fieldset>
  )
}
