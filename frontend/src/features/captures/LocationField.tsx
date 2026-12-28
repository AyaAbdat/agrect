import { MapPin } from "lucide-react"
import { lazy, Suspense, useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import type { BlockListItem } from "../blocks/types"
import { FieldError, outlineBtn } from "../weather/ui"
import { MapLoading, PointText } from "./CapturePlace"
import type { CapturePoint } from "./location"

const CaptureMap = lazy(() => import("./CaptureMap"))

/**
 * "Add my location" (P5b): the position is read once, only when the person taps the button.
 * On a computer the point can also be placed or moved by clicking the map.
 */
export function LocationField({
  point,
  onChange,
  locating,
  onLocating,
  blocks,
  blockId,
  error,
}: {
  point: CapturePoint | null
  onChange: (value: CapturePoint | null) => void
  locating: boolean
  onLocating: (value: boolean) => void
  blocks: BlockListItem[]
  blockId: string | null
  error: string | undefined
}) {
  const { t } = useTranslation()
  const [mapOpen, setMapOpen] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  // A late answer from the device is ignored after Stop, a hand-placed point or closing.
  const request = useRef(0)
  const onLocatingRef = useRef(onLocating)
  onLocatingRef.current = onLocating

  useEffect(
    () => () => {
      request.current += 1
      onLocatingRef.current(false)
    },
    [],
  )

  function stop() {
    request.current += 1
    onLocating(false)
  }

  function locate() {
    setProblem(null)
    if (!("geolocation" in navigator)) {
      setProblem("captures.location.errors.unsupported")
      return
    }
    request.current += 1
    const mine = request.current
    onLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (mine !== request.current) return
        onLocating(false)
        onChange({
          lat: coords.latitude.toFixed(6),
          lon: coords.longitude.toFixed(6),
          accuracy_m: Number.isFinite(coords.accuracy) ? coords.accuracy.toFixed(1) : null,
        })
      },
      (failure) => {
        if (mine !== request.current) return
        onLocating(false)
        setProblem(
          failure.code === failure.PERMISSION_DENIED
            ? "captures.location.errors.denied"
            : "captures.location.errors.failed",
        )
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 },
    )
  }

  function place(value: { lat: number; lon: number }) {
    stop()
    setProblem(null)
    onChange({ lat: value.lat.toFixed(6), lon: value.lon.toFixed(6), accuracy_m: null })
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="text-[13px] font-semibold">{t("captures.location.label")}</span>
      {point !== null ? <PointText point={point} /> : null}
      <div className="flex flex-wrap gap-2">
        {locating ? (
          <>
            <span role="status" className="inline-flex h-11 items-center text-[13px] text-mut">
              {t("captures.location.finding")}
            </span>
            <button type="button" className={`${outlineBtn} h-11`} onClick={stop}>
              {t("captures.location.stop")}
            </button>
          </>
        ) : (
          <button
            type="button"
            className={`${outlineBtn} inline-flex h-11 items-center gap-1.5`}
            onClick={locate}
          >
            <MapPin className="size-4" aria-hidden="true" />
            {t(point === null ? "captures.location.add" : "captures.location.again")}
          </button>
        )}
        <button
          type="button"
          className={`${outlineBtn} h-11 max-lg:hidden`}
          aria-expanded={mapOpen}
          onClick={() => setMapOpen(!mapOpen)}
        >
          {t(mapOpen ? "captures.location.hideMap" : "captures.location.place")}
        </button>
        {point !== null ? (
          <button type="button" className={`${outlineBtn} h-11`} onClick={() => onChange(null)}>
            {t("captures.location.remove")}
          </button>
        ) : null}
      </div>
      <FieldError message={problem ?? error} />
      {mapOpen ? (
        <div className="max-lg:hidden">
          <Suspense fallback={<MapLoading />}>
            <CaptureMap point={point} blocks={blocks} chosenBlockId={blockId} onPlace={place} />
          </Suspense>
          <p className="mt-1 text-[12px] text-mut">{t("captures.location.clickToMove")}</p>
        </div>
      ) : null}
      <p className="text-[12px] text-mut">
        {t(point !== null && blockId === null ? "captures.location.blockFound" : "captures.location.privacy")}
      </p>
    </div>
  )
}
