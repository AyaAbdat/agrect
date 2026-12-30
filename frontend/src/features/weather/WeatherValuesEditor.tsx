import { Check } from "lucide-react"
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Modal } from "../../components/Modal"
import { outlineBtn, primaryBtn } from "./ui"
import {
  WEATHER_VALUES,
  WEATHER_VALUES_MAX,
  pickedValues,
  useSaveWeatherValues,
  type WeatherPlace,
  type WeatherValueKey,
} from "./values"

/**
 * Edit: the person picks up to 5 weather values for the Today card or the top bar (D-141).
 * Today's radiation total is offered on desktop only; every value stays on the Weather page.
 */
export function WeatherValuesEditor({
  open,
  onClose,
  place,
}: {
  open: boolean
  onClose: () => void
  place: WeatherPlace
}) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const { save, saving } = useSaveWeatherValues()
  const [chosen, setChosen] = useState<WeatherValueKey[]>(() => pickedValues(user, place))
  const [error, setError] = useState(false)
  const wide = typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches

  useEffect(() => {
    if (open) {
      setChosen(pickedValues(user, place))
      setError(false)
    }
  }, [open, user, place])

  const options = WEATHER_VALUES.filter((item) => wide || !item.desktopOnly || chosen.includes(item.key))
  const full = chosen.length >= WEATHER_VALUES_MAX

  function toggle(key: WeatherValueKey) {
    setChosen((list) =>
      list.includes(key) ? list.filter((item) => item !== key) : list.length >= WEATHER_VALUES_MAX ? list : [...list, key],
    )
  }

  async function submit() {
    if (chosen.length === 0) return
    const ok = await save(place, chosen)
    if (ok) onClose()
    else setError(true)
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy={`weather-values-${place}`}
      title={t(place === "strip" ? "weatherValues.titleStrip" : "weatherValues.titleToday")}
      sub={t("weatherValues.sub", { max: WEATHER_VALUES_MAX })}
      footer={
        <>
          <button type="button" className={outlineBtn} onClick={onClose}>
            {t("weatherValues.cancel")}
          </button>
          <button
            type="button"
            className={`${primaryBtn} disabled:opacity-50`}
            disabled={saving || chosen.length === 0}
            onClick={() => void submit()}
          >
            {saving ? t("weatherValues.saving") : t("weatherValues.save")}
          </button>
        </>
      }
    >
      <p className="mb-2 text-[12px] font-semibold text-mut" dir="auto">
        {t("weatherValues.count", { count: chosen.length, max: WEATHER_VALUES_MAX })}
      </p>
      <ul className="flex flex-col gap-1.5">
        {options.map((item) => {
          const on = chosen.includes(item.key)
          const position = chosen.indexOf(item.key)
          return (
            <li key={item.key}>
              <button
                type="button"
                role="checkbox"
                aria-checked={on}
                disabled={!on && full}
                onClick={() => toggle(item.key)}
                className={`flex w-full items-center justify-between gap-3 rounded-xl border px-3 py-2.5 text-start text-[13px] disabled:cursor-not-allowed disabled:opacity-45 ${
                  on ? "border-pri bg-mint" : "border-line bg-white"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <span
                    className={`inline-flex size-5 items-center justify-center rounded-md border ${
                      on ? "border-pri bg-pri text-white" : "border-[#C7D2C9] bg-white"
                    }`}
                  >
                    {on ? <Check className="size-3.5" aria-hidden="true" /> : null}
                  </span>
                  <span className="font-semibold">{t(item.labelKey)}</span>
                </span>
                <span className="flex items-center gap-2 text-mut">
                  <bdi>{item.unit}</bdi>
                  {on ? (
                    <span className="inline-flex size-5 items-center justify-center rounded-full bg-pri text-[11px] font-bold text-white">
                      {position + 1}
                    </span>
                  ) : null}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      <p className="mt-3 text-[12px] text-mut">{t("weatherValues.allOnWeather")}</p>
      {error ? (
        <p role="alert" className="mt-2 text-[12px] font-medium text-red">
          {t("weatherValues.error")}
        </p>
      ) : null}
    </Modal>
  )
}
