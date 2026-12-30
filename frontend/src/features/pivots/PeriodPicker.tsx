import { useState } from "react"
import { useTranslation } from "react-i18next"
import type { Period } from "./costs"
import { Field, FormError, inputClass } from "./ui"
import { DateInput } from "../../components/DateInput"
import { seasonChoices, seasonText, type SeasonStart } from "../seasons/seasons"

const CUSTOM = "custom"

/**
 * A season (by harvest year, D-142) or free dates. Gives null while the dates are missing or in
 * the wrong order. ``current`` is the season today falls in; ``start`` the crop's season start.
 */
export function PeriodPicker({
  onChange,
  current,
  start,
}: {
  onChange: (period: Period | null) => void
  current: number
  start: SeasonStart
}) {
  const { t } = useTranslation()
  const [choice, setChoice] = useState(String(current))
  const [from, setFrom] = useState("")
  const [to, setTo] = useState("")
  const wrongOrder = from !== "" && to !== "" && from > to

  function changeDates(nextFrom: string, nextTo: string) {
    setFrom(nextFrom)
    setTo(nextTo)
    const ready = nextFrom !== "" && nextTo !== "" && nextFrom <= nextTo
    onChange(ready ? { from: nextFrom, to: nextTo } : null)
  }

  function changeChoice(next: string) {
    setChoice(next)
    if (next === CUSTOM) changeDates(from, to)
    else onChange({ season: Number(next) })
  }

  return (
    <div className="flex w-full flex-wrap items-start gap-3 sm:w-auto">
      <div className="w-full sm:w-56">
        <Field label={t("pivotCosts.period")}>
          <select
            className={inputClass}
            value={choice}
            onChange={(event) => changeChoice(event.target.value)}
            data-testid="season-picker"
          >
            {seasonChoices(current).map((year) => (
              <option key={year} value={year} dir="ltr">
                {t("pivotCosts.seasonYear", { year: seasonText(year, start) })}
              </option>
            ))}
            <option value={CUSTOM}>{t("pivotCosts.customDates")}</option>
          </select>
        </Field>
      </div>
      {choice === CUSTOM ? (
        <div className="grid w-full grid-cols-2 gap-3 sm:w-auto">
          <Field label={t("pivotCosts.from")}>
            <DateInput
              className={inputClass}
              value={from}
              onChange={(event) => changeDates(event.target.value, to)}
            />
          </Field>
          <Field label={t("pivotCosts.to")}>
            <DateInput
              className={inputClass}
              value={to}
              onChange={(event) => changeDates(from, event.target.value)}
            />
          </Field>
          {wrongOrder ? (
            <div className="col-span-2">
              <FormError message="pivotCosts.toBeforeFrom" />
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
