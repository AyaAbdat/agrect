import { useTranslation } from "react-i18next"
import { seasonChoices, seasonText, type SeasonStart } from "./seasons"

/**
 * Season picker (D-142): lists seasons by harvest year with their span, "2027 (2026-2027)".
 * ``current`` is the season today falls in for the crop (or the farm default).
 */
export function SeasonPicker({
  value,
  current,
  start,
  onChange,
  label,
  className,
}: {
  value: number
  current: number
  start: SeasonStart
  onChange: (season: number) => void
  label?: string
  className?: string
}) {
  const { t } = useTranslation()
  const choices = seasonChoices(current)
  if (!choices.includes(value)) choices.push(value)
  choices.sort((a, b) => b - a)
  return (
    <label className="flex items-center gap-2 text-[13px]">
      <span className="font-semibold text-mut">{label ?? t("seasons.season")}</span>
      <select
        className={className ?? "h-9 rounded-full border border-line bg-white px-3 text-[13px]"}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        data-testid="season-picker"
      >
        {choices.map((season) => (
          <option key={season} value={season} dir="ltr">
            {seasonText(season, start)}
            {season === current ? ` · ${t("seasons.current")}` : ""}
          </option>
        ))}
      </select>
    </label>
  )
}
