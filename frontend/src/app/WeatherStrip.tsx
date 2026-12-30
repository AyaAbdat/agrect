import { useLayoutEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { activeLang } from "../features/blocks/types"
import { WeatherValuesEditor } from "../features/weather/WeatherValuesEditor"
import { useWeatherValues, type ShownValue } from "../features/weather/values"

const GAP = 8 // px between strip parts (gap-2)

function Part({ part, first }: { part: ShownValue; first: boolean }) {
  const { t } = useTranslation()
  return (
    <span className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap">
      {first ? null : <span className="text-mut">·</span>}
      <span className="text-mut">{t(part.shortKey)}</span>
      <bdi className="font-semibold">{part.value}</bdi>
      <bdi className="font-semibold">{part.unit}</bdi>
    </span>
  )
}

/**
 * Top bar weather strip (urgent build 4, D-141): takes only the space left by the block pill
 * and the four buttons, never goes under them. Parts that do not fit hide from the strip's own
 * end behind a "+N" chip; when none fit, the strip is one "Météo · N" chip. Both open Weather.
 */
export function WeatherStrip({
  farmId,
  timeZone,
  weatherTo,
}: {
  farmId: string | null
  timeZone: string | null
  weatherTo: string
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { values } = useWeatherValues(farmId, timeZone, "strip", lang)
  const [editOpen, setEditOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const measure = useRef<HTMLDivElement>(null)
  const [shown, setShown] = useState(values.length)

  const signature = values.map((part) => `${part.key}:${part.value}`).join("|") + lang

  useLayoutEffect(() => {
    const outer = box.current
    const ruler = measure.current
    if (outer === null || ruler === null) return
    function fit() {
      if (outer === null || ruler === null) return
      // Narrow desktop (1024–1151 px): the whole strip is one "Météo · N" chip, as designed.
      if (window.innerWidth < 1152) {
        setShown(0)
        return
      }
      const widths = Array.from(
        ruler.querySelectorAll<HTMLElement>("[data-part]"),
        (el) => el.offsetWidth,
      )
      const more = ruler.querySelector<HTMLElement>("[data-more]")?.offsetWidth ?? 0
      const edit = ruler.querySelector<HTMLElement>("[data-edit]")?.offsetWidth ?? 0
      // Room inside the pill: its width minus padding (px-3.5 each side) and the Edit button.
      const room = outer.clientWidth - 28 - edit - GAP
      let used = 0
      let count = 0
      for (let i = 0; i < widths.length; i += 1) {
        const next = used + (i > 0 ? GAP : 0) + widths[i]
        const rest = i < widths.length - 1 ? GAP + more : 0
        if (next + rest > room) break
        used = next
        count = i + 1
      }
      setShown(count)
    }
    fit()
    const observer = new ResizeObserver(fit)
    observer.observe(outer)
    return () => observer.disconnect()
  }, [signature])

  const hidden = values.length - shown
  return (
    <div ref={box} className="relative flex min-w-0 flex-1 items-center">
      {/* Hidden copy used only to measure each part at its natural width; clipped so it never widens the page. */}
      <div
        aria-hidden="true"
        className="pointer-events-none invisible absolute inset-0 overflow-hidden"
      >
        <div
          ref={measure}
          className="absolute start-0 top-0 flex w-max items-center gap-2 text-[12px]"
        >
          {values.map((part, index) => (
            <span key={part.key} data-part>
              <Part part={part} first={index === 0} />
            </span>
          ))}
          <span data-more className="rounded-full px-2 py-0.5 font-semibold">
            +{values.length}
          </span>
          <span data-edit className="rounded-full border px-2.5 py-0.5 font-semibold">
            {t("weatherValues.edit")}
          </span>
        </div>
      </div>
      {shown === 0 ? (
        <Link
          to={weatherTo}
          className="inline-flex h-9 shrink-0 items-center rounded-full border border-line px-2 text-[12px] font-semibold"
          aria-label={t("weatherValues.openWeather")}
        >
          <span className="rounded-full bg-mint px-2.5 py-1 text-pri">
            {t("weatherValues.chip", { count: values.length })}
          </span>
        </Link>
      ) : (
        <div className="inline-flex h-9 min-w-0 max-w-full items-center gap-2 overflow-hidden rounded-full border border-line px-3.5 text-[12px]">
          {values.slice(0, shown).map((part, index) => (
            <Part key={part.key} part={part} first={index === 0} />
          ))}
          {hidden > 0 ? (
            <Link
              to={weatherTo}
              className="shrink-0 rounded-full bg-mint px-2 py-0.5 font-semibold text-pri"
              aria-label={t("weatherValues.moreHidden", { count: hidden })}
            >
              +{hidden}
            </Link>
          ) : null}
          <button
            type="button"
            className="shrink-0 rounded-full border border-line px-2.5 py-0.5 font-semibold text-mut hover:text-text"
            onClick={() => setEditOpen(true)}
          >
            {t("weatherValues.edit")}
          </button>
        </div>
      )}
      <WeatherValuesEditor open={editOpen} onClose={() => setEditOpen(false)} place="strip" />
    </div>
  )
}
