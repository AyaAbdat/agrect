import { useQuery, useQueryClient } from "@tanstack/react-query"
import { GripVertical, LocateFixed, Trash2 } from "lucide-react"
import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react"
import { useTranslation } from "react-i18next"
import { Link, useNavigate } from "react-router"
import { cn } from "@/lib/utils"
import { useAuth } from "../../app/auth"
import { Modal } from "../../components/Modal"
import type { GeoPolygon } from "../../components/map/geometry"
import { SatelliteMap, type MapPoint, type MarkerPosition } from "../../components/map/SatelliteMap"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { canAdd, canSee } from "../../lib/access"
import { UNIT_HA, UNIT_M } from "../../lib/units"
import {
  FieldError,
  FieldLabel,
  LoadError,
  PageHeader,
  PageSkeleton,
  SourceTag,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import {
  borderErrorKey,
  borderKey,
  borderPath,
  formatArea,
  formatMetres,
  type BorderMeasure,
  type BorderSource,
  type FarmBorder,
} from "./border"

type DraftPoint = {
  key: string
  lat: number
  lon: number
  source: BorderSource
  accuracy_m: number | null
}

const MAX_POINTS = 500
// Every control on this page is at least 44 px tall (phone use in the field).
const TAP = "h-11"

function draftFrom(border: FarmBorder): DraftPoint[] {
  return border.points.map((point) => ({
    key: crypto.randomUUID(),
    lat: Number(point.lat),
    lon: Number(point.lon),
    source: point.source,
    accuracy_m: point.accuracy_m === null ? null : Number(point.accuracy_m),
  }))
}

function wirePoints(points: DraftPoint[]) {
  return points.map((point) => ({
    lat: point.lat.toFixed(6),
    lon: point.lon.toFixed(6),
    source: point.source,
    accuracy_m: point.accuracy_m === null ? null : point.accuracy_m.toFixed(1),
  }))
}

function useWideScreen(): boolean {
  const query = "(min-width: 1024px)"
  const [wide, setWide] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setWide(media.matches)
    media.addEventListener("change", update)
    return () => media.removeEventListener("change", update)
  }, [])
  return wide
}

function parseDegrees(value: string, limit: number): number | null {
  const trimmed = value.trim().replace(",", ".")
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) return null
  const parsed = Number(trimmed)
  return Math.abs(parsed) <= limit ? parsed : null
}

function TypeCoordinates({ onAdd, disabled }: { onAdd: (lat: number, lon: number) => void; disabled: boolean }) {
  const { t } = useTranslation()
  const [lat, setLat] = useState("")
  const [lon, setLon] = useState("")
  const [errors, setErrors] = useState<{ lat?: string; lon?: string }>({})

  function add() {
    const parsedLat = parseDegrees(lat, 90)
    const parsedLon = parseDegrees(lon, 180)
    const next: { lat?: string; lon?: string } = {}
    if (parsedLat === null) next.lat = "farmBorder.errors.lat"
    if (parsedLon === null) next.lon = "farmBorder.errors.lon"
    setErrors(next)
    if (parsedLat === null || parsedLon === null) return
    onAdd(parsedLat, parsedLon)
    setLat("")
    setLon("")
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-2">
        <label className="block min-w-0">
          <FieldLabel label={t("farmDetails.latLabel")} />
          <input
            className={fieldClass}
            inputMode="decimal"
            dir="ltr"
            lang="en"
            placeholder="36.753800"
            value={lat}
            aria-invalid={errors.lat !== undefined}
            onChange={(event) => setLat(event.target.value)}
          />
          <FieldError message={errors.lat} />
        </label>
        <label className="block min-w-0">
          <FieldLabel label={t("farmDetails.lonLabel")} />
          <input
            className={fieldClass}
            inputMode="decimal"
            dir="ltr"
            lang="en"
            placeholder="3.058800"
            value={lon}
            aria-invalid={errors.lon !== undefined}
            onChange={(event) => setLon(event.target.value)}
          />
          <FieldError message={errors.lon} />
        </label>
      </div>
      <button type="button" className={cn(outlineBtn, TAP, "self-start")} disabled={disabled} onClick={add}>
        {t("farmBorder.addTyped")}
      </button>
    </div>
  )
}

function PointList({
  points,
  onDelete,
  onMove,
}: {
  points: DraftPoint[]
  onDelete: (key: string) => void
  onMove: (from: number, to: number) => void
}) {
  const { t } = useTranslation()
  const [dragIndex, setDragIndex] = useState<number | null>(null)
  // Pointer moves can arrive faster than renders: the ref always holds the current position.
  const dragRef = useRef<number | null>(null)

  function track(index: number | null) {
    dragRef.current = index
    setDragIndex(index)
  }

  function startDrag(event: PointerEvent<HTMLButtonElement>, index: number) {
    event.currentTarget.setPointerCapture(event.pointerId)
    track(index)
  }

  function moveDrag(event: PointerEvent<HTMLButtonElement>) {
    const from = dragRef.current
    if (from === null) return
    const target = document
      .elementFromPoint(event.clientX, event.clientY)
      ?.closest<HTMLElement>("[data-point-index]")
    if (target === null || target === undefined) return
    const over = Number(target.dataset.pointIndex)
    if (Number.isInteger(over) && over !== from) {
      onMove(from, over)
      track(over)
    }
  }

  if (points.length === 0) {
    return <p className="py-4 text-center text-[13px] text-mut">{t("farmBorder.noPoints")}</p>
  }
  return (
    <ol className="flex flex-col gap-1.5">
      {points.map((point, index) => (
        <li
          key={point.key}
          data-point-index={index}
          className={`flex items-center gap-2 rounded-xl border px-1 py-0.5 text-[12px] ${dragIndex === index ? "border-pri bg-mint" : "border-line bg-white"}`}
        >
          <button
            type="button"
            className="flex size-11 shrink-0 cursor-grab touch-none items-center justify-center text-mut"
            aria-label={t("farmBorder.dragToReorder")}
            onPointerDown={(event) => startDrag(event, index)}
            onPointerMove={moveDrag}
            onPointerUp={() => track(null)}
            onPointerCancel={() => track(null)}
          >
            <GripVertical className="size-4" aria-hidden="true" />
          </button>
          <span className="w-5 shrink-0 font-bold">{index + 1}</span>
          <span className="min-w-0 flex-1">
            <span dir="ltr" className="block truncate tabular-nums">
              {point.lat.toFixed(6)}, {point.lon.toFixed(6)}
            </span>
            <span className="text-mut">
              {t(`farmBorder.source.${point.source}`)}
              {point.accuracy_m !== null
                ? ` · ${t("farmBorder.accuracy", { value: Math.round(point.accuracy_m) })}`
                : ""}
            </span>
          </span>
          <button
            type="button"
            className="flex size-11 shrink-0 items-center justify-center text-red"
            aria-label={t("farmBorder.deletePoint", { number: index + 1 })}
            onClick={() => onDelete(point.key)}
          >
            <Trash2 className="size-4" aria-hidden="true" />
          </button>
        </li>
      ))}
    </ol>
  )
}

export function FarmBorderPage() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? i18n.language
  const { currentFarmId, access } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const wide = useWideScreen()
  const farmId = currentFarmId ?? ""
  const borderQuery = useQuery({
    queryKey: borderKey(currentFarmId),
    queryFn: () => apiGet<FarmBorder>(borderPath(farmId)),
    enabled: currentFarmId !== null,
  })
  const [points, setPoints] = useState<DraftPoint[]>([])
  const [step, setStep] = useState<"points" | "review">("points")
  const [measure, setMeasure] = useState<BorderMeasure | null>(null)
  const [reason, setReason] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [locating, setLocating] = useState(false)
  const [locateNote, setLocateNote] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [removeError, setRemoveError] = useState<string | null>(null)
  const seeded = useRef(false)

  useEffect(() => {
    if (borderQuery.data === undefined || seeded.current) return
    seeded.current = true
    setPoints(draftFrom(borderQuery.data))
  }, [borderQuery.data])

  const savedOutline: GeoPolygon | null = useMemo(() => {
    const saved = borderQuery.data?.points ?? []
    if (saved.length < 3) return null
    const ring = saved.map((point) => [Number(point.lon), Number(point.lat)] as [number, number])
    return { type: "Polygon", coordinates: [[...ring, ring[0]!]] }
  }, [borderQuery.data])

  const full = points.length >= MAX_POINTS

  function addPoint(lat: number, lon: number, source: BorderSource, accuracy: number | null) {
    if (full) return
    setPoints((current) => [
      ...current,
      { key: crypto.randomUUID(), lat, lon, source, accuracy_m: accuracy },
    ])
    setError(null)
  }

  function addMyLocation() {
    setLocateNote(null)
    if (!("geolocation" in navigator)) {
      setLocateNote("farmBorder.errors.noGeolocation")
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false)
        addPoint(
          position.coords.latitude,
          position.coords.longitude,
          "walk",
          Math.round(position.coords.accuracy * 10) / 10,
        )
      },
      (failure) => {
        setLocating(false)
        setLocateNote(
          failure.code === failure.PERMISSION_DENIED
            ? "farmBorder.errors.locationDenied"
            : "farmBorder.errors.locationUnavailable",
        )
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 },
    )
  }

  function move(from: number, to: number) {
    setPoints((current) => {
      const next = [...current]
      const [item] = next.splice(from, 1)
      if (item !== undefined) next.splice(to, 0, item)
      return next
    })
  }

  async function review() {
    setBusy(true)
    setError(null)
    try {
      const result = await apiSend<BorderMeasure>("POST", `${borderPath(farmId)}/preview`, {
        points: wirePoints(points),
      })
      setMeasure(result)
      setStep("review")
    } catch (failure) {
      setError(borderErrorKey(failure instanceof ApiError ? failure.fields.points : undefined))
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    if (borderQuery.data === undefined) return
    setBusy(true)
    setError(null)
    try {
      await apiSend<FarmBorder>(
        "PUT",
        borderPath(farmId),
        { points: wirePoints(points), reason: reason.trim() === "" ? null : reason.trim() },
        { "If-Match": String(borderQuery.data.version) },
      )
      await queryClient.invalidateQueries({ queryKey: borderKey(currentFarmId) })
      await queryClient.invalidateQueries({ queryKey: ["farm", currentFarmId] })
      void navigate("/settings/farm-details")
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        setError("farmBorder.errors.conflict")
      } else {
        setError(borderErrorKey(failure instanceof ApiError ? failure.fields.points : undefined))
      }
      setBusy(false)
    }
  }

  async function remove() {
    if (borderQuery.data === undefined) return
    setBusy(true)
    setRemoveError(null)
    try {
      await apiSend("DELETE", borderPath(farmId), undefined, {
        "If-Match": String(borderQuery.data.version),
      })
      await queryClient.invalidateQueries({ queryKey: borderKey(currentFarmId) })
      await queryClient.invalidateQueries({ queryKey: ["farm", currentFarmId] })
      void navigate("/settings/farm-details")
    } catch (failure) {
      setRemoveError(
        failure instanceof ApiError && failure.status === 409
          ? "farmBorder.errors.conflict"
          : "farmBorder.errors.remove",
      )
      setBusy(false)
    }
  }

  if (currentFarmId === null) return null
  // The border route is read with Blocks and maps; writing also needs Farm settings with add.
  if (!canAdd(access, "farm_settings") || !canSee(access, "blocks_maps")) {
    return (
      <div className="flex flex-col gap-4">
        <PageHeader crumb={t("settings.crumb")} title={t("farmBorder.title")} />
        <p className={cardClass}>{t("farmBorder.noAccess")}</p>
      </div>
    )
  }
  if (borderQuery.isPending) return <PageSkeleton />
  if (borderQuery.isError) return <LoadError onRetry={() => void borderQuery.refetch()} />

  const mapPoints: MapPoint[] = points.map((point, index) => ({
    id: point.key,
    lat: point.lat,
    lon: point.lon,
    color: "#2D6A4F",
    label: String(index + 1),
  }))
  const borderLine: MarkerPosition[] = points.map((point) => ({ lat: point.lat, lon: point.lon }))

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={`${t("settings.crumb")} › ${t("settings.farmDetails")}`}
        title={t("farmBorder.title")}
        sub={t(step === "points" ? "farmBorder.subPoints" : "farmBorder.subReview")}
        actions={
          <Link to="/settings/farm-details" className={cn(outlineBtn, TAP, "inline-flex items-center")}>
            {t("farmBorder.back")}
          </Link>
        }
      />
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
        <div className="min-w-0 lg:flex-1">
          <SatelliteMap
            height={wide ? 560 : 340}
            fitTo={savedOutline}
            border={borderLine}
            points={mapPoints}
            onMapClick={
              step === "points"
                ? (position) => addPoint(position.lat, position.lon, "map", null)
                : undefined
            }
          />
          {step === "points" ? (
            <p className="mt-2 text-[12px] text-mut">{t("farmBorder.mapHint")}</p>
          ) : null}
        </div>

        <aside className={`${cardClass} flex flex-col gap-4 lg:w-[380px] lg:shrink-0`}>
          {step === "points" ? (
            <>
              <div className="flex flex-col gap-2">
                <button
                  type="button"
                  className={cn(primaryBtn, TAP, "inline-flex items-center justify-center gap-2")}
                  disabled={locating || full}
                  onClick={addMyLocation}
                >
                  <LocateFixed className="size-4" aria-hidden="true" />
                  {locating ? t("farmBorder.locating") : t("farmBorder.addMyLocation")}
                </button>
                <FieldError message={locateNote ?? undefined} />
              </div>
              <details className="rounded-xl border border-line px-3 py-0.5">
                <summary className="flex min-h-11 cursor-pointer items-center text-[13px] font-semibold">
                  {t("farmBorder.typeCoordinates")}
                </summary>
                <div className="pt-3">
                  <TypeCoordinates disabled={full} onAdd={(lat, lon) => addPoint(lat, lon, "typed", null)} />
                </div>
              </details>
              <div>
                <h2 className="mb-2 text-[14px] font-bold">
                  {t("farmBorder.points", { count: points.length })}
                </h2>
                <PointList
                  points={points}
                  onMove={move}
                  onDelete={(key) => setPoints((current) => current.filter((point) => point.key !== key))}
                />
                {full ? <p className="mt-2 text-[12px] text-mut">{t("farmBorder.errors.tooMany")}</p> : null}
              </div>
              <FieldError message={error ?? undefined} />
              <button
                type="button"
                className={cn(primaryBtn, TAP)}
                disabled={points.length < 3 || busy}
                onClick={() => void review()}
              >
                {busy ? t("farmBorder.measuring") : t("farmBorder.review")}
              </button>
              {points.length < 3 ? (
                <p className="-mt-2 text-[12px] text-mut">{t("farmBorder.needThree")}</p>
              ) : null}
              {borderQuery.data.points.length > 0 ? (
                <button
                  type="button"
                  className={cn(outlineBtn, TAP, "border-red text-red")}
                  disabled={busy}
                  onClick={() => {
                    setRemoveError(null)
                    setConfirmRemove(true)
                  }}
                >
                  {t("farmBorder.remove")}
                </button>
              ) : null}
            </>
          ) : (
            <>
              <dl className="grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-[#F9FAFB] p-3">
                  <dt className="text-[12px] text-mut">{t("farmBorder.area")}</dt>
                  <dd className="mt-1 text-[20px] font-bold" dir="ltr">
                    {measure !== null ? formatArea(measure.area_ha, lang) : "—"} {UNIT_HA}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F9FAFB] p-3">
                  <dt className="text-[12px] text-mut">{t("farmBorder.perimeter")}</dt>
                  <dd className="mt-1 text-[20px] font-bold" dir="ltr">
                    {measure !== null ? formatMetres(measure.perimeter_m, lang) : "—"} {UNIT_M}
                  </dd>
                </div>
              </dl>
              <div className="flex items-center gap-2 text-[12px] text-mut">
                <SourceTag kind="calculated" />
                {t("farmBorder.measuredBy", { count: points.length })}
              </div>
              <label className="block">
                <FieldLabel label={t("farmBorder.reason")} tag="optional" />
                <textarea
                  className={`${fieldClass} min-h-[72px] py-2`}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              </label>
              <FieldError message={error ?? undefined} />
              <div className="flex justify-end gap-2">
                <button type="button" className={cn(outlineBtn, TAP)} onClick={() => setStep("points")}>
                  {t("farmBorder.editPoints")}
                </button>
                <button type="button" className={cn(primaryBtn, TAP)} disabled={busy} onClick={() => void save()}>
                  {busy ? t("farmDetails.saving") : t("farmBorder.save")}
                </button>
              </div>
            </>
          )}
        </aside>
      </div>
      <Modal
        open={confirmRemove}
        onClose={() => setConfirmRemove(false)}
        labelledBy="remove-border-title"
        title={t("farmBorder.removeTitle")}
        sub={t("farmBorder.removeText")}
        footer={
          <>
            {removeError !== null ? (
              <p className="me-auto self-center text-[12px] text-red">{t(removeError)}</p>
            ) : null}
            <button
              type="button"
              className={cn(outlineBtn, TAP)}
              disabled={busy}
              onClick={() => setConfirmRemove(false)}
            >
              {t("journal.cancel")}
            </button>
            <button
              type="button"
              className={cn(primaryBtn, TAP, "bg-red")}
              disabled={busy}
              onClick={() => void remove()}
            >
              {busy ? t("farmBorder.removing") : t("farmBorder.removeConfirm")}
            </button>
          </>
        }
      >
        <p className="text-[13px] text-mut">
          {t("farmBorder.removeDetail", { count: borderQuery.data.points.length })}
        </p>
      </Modal>
    </div>
  )
}
