import { Navigation } from "lucide-react"
import { lazy, Suspense, useState } from "react"
import { useTranslation } from "react-i18next"
import { outlineBtn } from "../weather/ui"
import { activeLang, type BlockListItem } from "../blocks/types"
import { accuracyText, directionsUrl, type CapturePoint } from "./location"

const CaptureMap = lazy(() => import("./CaptureMap"))

export function MapLoading() {
  return <div className="h-[240px] animate-pulse rounded-[14px] bg-[#E5E7EB]" />
}

/** Coordinates of a point with the device's accuracy, or "Placed by hand". */
export function PointText({ point }: { point: CapturePoint }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  return (
    <p className="flex flex-wrap items-center gap-x-2 text-[13px]">
      <span dir="ltr" className="font-semibold">
        {point.lat}, {point.lon}
      </span>
      {point.accuracy_m !== null ? (
        <span dir="ltr" className="text-mut">
          {t("captures.location.accuracy", { value: accuracyText(point.accuracy_m, lang) })}
        </span>
      ) : (
        <span className="text-mut">{t("captures.location.byHand")}</span>
      )}
    </p>
  )
}

/** What the receiver sees (P5b): coordinates, pin on the map and a Directions link. */
export function CapturePlace({ point, blocks }: { point: CapturePoint; blocks: BlockListItem[] }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-2 flex flex-col gap-2">
      <PointText point={point} />
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={`${outlineBtn} h-11`}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {t(open ? "captures.location.hideMap" : "captures.location.showMap")}
        </button>
        <a
          href={directionsUrl(point)}
          target="_blank"
          rel="noreferrer"
          className={`${outlineBtn} inline-flex h-11 items-center gap-1.5`}
        >
          <Navigation className="size-4" aria-hidden="true" />
          {t("captures.location.directions")}
        </a>
      </div>
      {open ? (
        <Suspense fallback={<MapLoading />}>
          <CaptureMap point={point} blocks={blocks} chosenBlockId={null} />
        </Suspense>
      ) : null}
    </div>
  )
}
