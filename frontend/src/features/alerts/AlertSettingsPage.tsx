import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { NavLink } from "react-router"
import { Button } from "@/components/ui/button"
import { useAuth } from "../../app/auth"
import { settingsNav, settingsPath } from "../../app/navigation"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { crumbClass, navItemClass, sectionLabelClass } from "../../lib/navStyles"
import { UNIT_HOURS, UNIT_TEMP_C } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { asNumber, decimalInput, isDecimal, wireDecimal } from "../weather/format"
import { FieldError, FieldLabel, LoadError, PageSkeleton, primaryBtn } from "../weather/ui"
import type { AlertSettings } from "./types"

type FieldErrors = {
  frost_threshold_c?: string
  heat_threshold_c?: string
  weather_stale_hours?: string
}

function serverErrorKey(code: string): string {
  switch (code) {
    case "weather.frost_c_out_of_range":
      return "weather.errors.frostRange"
    case "weather.heat_c_out_of_range":
      return "weather.errors.heatRange"
    case "conflict.version":
    case "conflict.version_required":
      return "alerts.errors.conflict"
    default:
      return "alerts.errors.save"
  }
}

export function AlertSettingsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const queryClient = useQueryClient()
  const farmId = currentFarmId

  const settingsQuery = useQuery({
    queryKey: ["alert-settings", farmId],
    queryFn: () => apiGet<AlertSettings>(`/v1/farms/${farmId}/alert-settings`),
    enabled: farmId !== null,
  })

  const [frostInput, setFrostInput] = useState("")
  const [heatInput, setHeatInput] = useState("")
  const [staleInput, setStaleInput] = useState("")
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [savedNotice, setSavedNotice] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const data = settingsQuery.data
    if (data === undefined) return
    setFrostInput(decimalInput(data.frost_threshold_c))
    setHeatInput(decimalInput(data.heat_threshold_c))
    setStaleInput(String(data.weather_stale_hours))
    setFieldErrors({})
  }, [settingsQuery.data])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (farmId === null || settingsQuery.data === undefined) return
    setFormError(null)
    setSavedNotice(false)

    const nextErrors: FieldErrors = {}
    if (frostInput.trim() !== "" && !isDecimal(frostInput)) {
      nextErrors.frost_threshold_c = "weather.errors.number"
    }
    if (heatInput.trim() !== "" && !isDecimal(heatInput)) {
      nextErrors.heat_threshold_c = "weather.errors.number"
    }
    const staleTrimmed = staleInput.trim()
    const staleParsed = Number(staleTrimmed)
    if (
      staleTrimmed === "" ||
      !/^\d+$/.test(staleTrimmed) ||
      staleParsed < 1 ||
      staleParsed > 168
    ) {
      nextErrors.weather_stale_hours = "alerts.errors.staleRange"
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors)
      return
    }

    setFieldErrors({})
    setSaving(true)
    try {
      const updated = await apiSend<AlertSettings>(
        "PUT",
        `/v1/farms/${farmId}/alert-settings`,
        {
          frost_threshold_c: wireDecimal(frostInput),
          heat_threshold_c: wireDecimal(heatInput),
          weather_stale_hours: staleParsed,
        },
        { "If-Match": String(settingsQuery.data.version) },
      )
      queryClient.setQueryData(["alert-settings", farmId], updated)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["alerts", farmId] }),
        queryClient.invalidateQueries({ queryKey: ["thresholds", farmId] }),
        queryClient.invalidateQueries({ queryKey: ["weather", farmId] }),
      ])
      setSavedNotice(true)
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409 || error.status === 412 || error.status === 428) {
          setFormError("alerts.errors.conflict")
          void settingsQuery.refetch()
        } else {
          const mapped: FieldErrors = {}
          const frostErr = error.fields.frost_threshold_c ?? error.fields.frost_c
          const heatErr = error.fields.heat_threshold_c ?? error.fields.heat_c
          const staleErr = error.fields.weather_stale_hours
          if (frostErr !== undefined) mapped.frost_threshold_c = serverErrorKey(frostErr)
          if (heatErr !== undefined) mapped.heat_threshold_c = serverErrorKey(heatErr)
          if (staleErr !== undefined) {
            mapped.weather_stale_hours =
              staleErr === "alerts.weather_stale_hours_out_of_range"
                ? "alerts.errors.staleRange"
                : "alerts.errors.staleRange"
          }
          if (Object.keys(mapped).length > 0) {
            setFieldErrors(mapped)
          } else {
            setFormError(serverErrorKey(error.code))
          }
        }
      } else {
        setFormError("alerts.errors.save")
      }
    } finally {
      setSaving(false)
    }
  }

  if (farmId === null) return null

  const settings = settingsQuery.data
  const effectiveFrost =
    settings === undefined
      ? "—"
      : formatNumber(asNumber(settings.frost_threshold_effective_c), 1, lang)

  return (
    <div className="flex flex-col gap-5">
      <header>
        <p className={crumbClass}>{t("settings.crumb")}</p>
        <h1 className="text-[24px] font-bold leading-tight">{t("settings.title")}</h1>
        <p className="mt-1 text-mut">{t("settings.sub")}</p>
      </header>
      <div className="flex items-start gap-5">
        <nav className="w-[260px] shrink-0 rounded-2xl border border-line bg-white p-3">
          {settingsNav.map((group) => (
            <div key={group.labelKey}>
              <p className={sectionLabelClass}>{t(group.labelKey)}</p>
              {group.items.map((item) => (
                <NavLink
                  key={item.id}
                  to={settingsPath(item.id)}
                  end
                  className={({ isActive }) => navItemClass(isActive)}
                >
                  {t(item.labelKey)}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <section className="min-w-0 flex-1">
          {settingsQuery.isLoading ? <PageSkeleton /> : null}
          {settingsQuery.isError ? (
            <LoadError onRetry={() => void settingsQuery.refetch()} />
          ) : null}
          {settingsQuery.isSuccess && settings !== undefined ? (
            <form
              className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-5"
              onSubmit={(event) => void handleSubmit(event)}
              noValidate
            >
              <div>
                <h2 className="text-[16px] font-bold">{t("settings.alerts")}</h2>
                <p className="mt-1 text-[13px] text-mut">{t("alerts.settings.sub")}</p>
              </div>

              <label className="block min-w-0">
                <FieldLabel label={t("alerts.settings.frostLabel")} tag="optional" />
                <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] pe-3 focus-within:ring-2 focus-within:ring-mint">
                  <input
                    type="text"
                    inputMode="decimal"
                    dir="ltr"
                    lang="en"
                    autoComplete="off"
                    placeholder={decimalInput(settings.frost_threshold_effective_c)}
                    value={frostInput}
                    aria-invalid={fieldErrors.frost_threshold_c !== undefined}
                    onChange={(event) => {
                      setFrostInput(event.target.value)
                      setFieldErrors((prev) => ({ ...prev, frost_threshold_c: undefined }))
                      setSavedNotice(false)
                    }}
                    className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
                  />
                  <span className="text-mut">{UNIT_TEMP_C}</span>
                </span>
                <p className="mt-1 text-[12px] text-mut">
                  {t("alerts.settings.frostHint", { value: effectiveFrost })}
                </p>
                <FieldError message={fieldErrors.frost_threshold_c} />
              </label>

              <label className="block min-w-0">
                <FieldLabel label={t("alerts.settings.heatLabel")} tag="optional" />
                <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] pe-3 focus-within:ring-2 focus-within:ring-mint">
                  <input
                    type="text"
                    inputMode="decimal"
                    dir="ltr"
                    lang="en"
                    autoComplete="off"
                    value={heatInput}
                    aria-invalid={fieldErrors.heat_threshold_c !== undefined}
                    onChange={(event) => {
                      setHeatInput(event.target.value)
                      setFieldErrors((prev) => ({ ...prev, heat_threshold_c: undefined }))
                      setSavedNotice(false)
                    }}
                    className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
                  />
                  <span className="text-mut">{UNIT_TEMP_C}</span>
                </span>
                <p className="mt-1 text-[12px] text-mut">{t("alerts.settings.heatHint")}</p>
                <FieldError message={fieldErrors.heat_threshold_c} />
              </label>

              <label className="block min-w-0">
                <FieldLabel label={t("alerts.settings.staleLabel")} tag="required" />
                <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] pe-3 focus-within:ring-2 focus-within:ring-mint">
                  <input
                    type="text"
                    inputMode="numeric"
                    dir="ltr"
                    lang="en"
                    autoComplete="off"
                    value={staleInput}
                    aria-invalid={fieldErrors.weather_stale_hours !== undefined}
                    onChange={(event) => {
                      setStaleInput(event.target.value)
                      setFieldErrors((prev) => ({ ...prev, weather_stale_hours: undefined }))
                      setSavedNotice(false)
                    }}
                    className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
                  />
                  <span className="text-mut">{UNIT_HOURS}</span>
                </span>
                <p className="mt-1 text-[12px] text-mut">{t("alerts.settings.staleHint")}</p>
                <FieldError message={fieldErrors.weather_stale_hours} />
              </label>

              {savedNotice ? (
                <div
                  role="status"
                  className="rounded-xl bg-mint px-4 py-3 text-[13px] font-medium text-pri"
                >
                  {t("alerts.settings.saved")}
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-3">
                <FieldError message={formError ?? undefined} />
                <Button type="submit" className={primaryBtn} disabled={saving}>
                  {saving ? t("alerts.settings.saving") : t("alerts.settings.save")}
                </Button>
              </div>
            </form>
          ) : null}
        </section>
      </div>
    </div>
  )
}
