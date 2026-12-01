import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { NavLink } from "react-router"
import { Button } from "@/components/ui/button"
import { settingsNav, settingsPath } from "../../app/navigation"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { crumbClass, navItemClass, sectionLabelClass } from "../../lib/navStyles"
import {
  ChoiceChip,
  FieldError,
  LoadError,
  PageSkeleton,
  primaryBtn,
} from "../weather/ui"
import type { HumidityDeficitUnit, LightUnit, MeProfile } from "./types"

const ALWAYS_METRIC_ROWS: { labelKey: string; unit: string }[] = [
  { labelKey: "unitsPage.metric.mass", unit: "kg" },
  { labelKey: "unitsPage.metric.area", unit: "ha" },
  { labelKey: "unitsPage.metric.yield", unit: "kg/ha" },
  { labelKey: "unitsPage.metric.water", unit: "mm · m³/ha" },
  { labelKey: "unitsPage.metric.salinity", unit: "dS/m" },
  { labelKey: "unitsPage.metric.temperature", unit: "°C" },
  { labelKey: "unitsPage.metric.length", unit: "mm · m" },
]

export function UnitsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => apiGet<MeProfile>("/v1/me"),
  })

  const [light, setLight] = useState<LightUnit>("j_cm2")
  const [humidityDeficit, setHumidityDeficit] = useState<HumidityDeficitUnit>("g_m3")
  const [formError, setFormError] = useState<string | null>(null)
  const [savedNotice, setSavedNotice] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const units = meQuery.data?.units
    if (units === null || units === undefined) return
    setLight(units.light)
    setHumidityDeficit(units.humidity_deficit)
  }, [meQuery.data])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const me = meQuery.data
    if (me === undefined || saving) return
    setFormError(null)
    setSavedNotice(false)
    setSaving(true)

    try {
      const headers: Record<string, string> = {}
      if (me.version !== undefined) headers["If-Match"] = String(me.version)
      const updated = await apiSend<MeProfile>(
        "PATCH",
        "/v1/me",
        {
          units: {
            light,
            humidity_deficit: humidityDeficit,
          },
        },
        headers,
      )
      queryClient.setQueryData(["me"], updated)
      setSavedNotice(true)
    } catch (error: unknown) {
      if (
        error instanceof ApiError &&
        (error.status === 409 || error.status === 412 || error.status === 428)
      ) {
        setFormError("unitsPage.errors.conflict")
        void meQuery.refetch()
      } else {
        setFormError("unitsPage.errors.save")
      }
    } finally {
      setSaving(false)
    }
  }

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
          {meQuery.isLoading ? <PageSkeleton /> : null}
          {meQuery.isError ? <LoadError onRetry={() => void meQuery.refetch()} /> : null}
          {meQuery.isSuccess && meQuery.data !== undefined ? (
            <form
              className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-6"
              onSubmit={(event) => void handleSubmit(event)}
              noValidate
            >
              <div>
                <h2 className="text-[16px] font-bold">{t("unitsPage.title")}</h2>
                <p className="mt-1 text-[13px] text-mut">{t("unitsPage.sub")}</p>
              </div>

              <div>
                <span className="mb-2 block text-[13px] font-semibold">
                  {t("unitsPage.lightLabel")}
                </span>
                <div className="flex flex-wrap gap-2">
                  <ChoiceChip
                    selected={light === "j_cm2"}
                    onClick={() => {
                      setLight("j_cm2")
                      setSavedNotice(false)
                    }}
                  >
                    {t("unitsPage.light.j_cm2")}
                  </ChoiceChip>
                  <ChoiceChip
                    selected={light === "mol_m2_par"}
                    onClick={() => {
                      setLight("mol_m2_par")
                      setSavedNotice(false)
                    }}
                  >
                    {t("unitsPage.light.mol_m2_par")}
                  </ChoiceChip>
                </div>
              </div>

              <div>
                <span className="mb-2 block text-[13px] font-semibold">
                  {t("unitsPage.humidityDeficitLabel")}
                </span>
                <div className="flex flex-wrap gap-2">
                  <ChoiceChip
                    selected={humidityDeficit === "g_m3"}
                    onClick={() => {
                      setHumidityDeficit("g_m3")
                      setSavedNotice(false)
                    }}
                  >
                    {t("unitsPage.humidityDeficit.g_m3")}
                  </ChoiceChip>
                  <ChoiceChip
                    selected={humidityDeficit === "g_kg"}
                    onClick={() => {
                      setHumidityDeficit("g_kg")
                      setSavedNotice(false)
                    }}
                  >
                    {t("unitsPage.humidityDeficit.g_kg")}
                  </ChoiceChip>
                </div>
              </div>

              <p className="text-[12px] text-mut">{t("unitsPage.conversionNote")}</p>

              <div className="rounded-2xl border border-line bg-[#FAFAFA] p-4">
                <h3 className="mb-2 text-[14px] font-bold">{t("unitsPage.alwaysMetric")}</h3>
                <ul className="divide-y divide-line">
                  {ALWAYS_METRIC_ROWS.map((row) => (
                    <li
                      key={row.labelKey}
                      className="flex items-center justify-between gap-4 py-2.5 text-[13px]"
                    >
                      <span className="text-mut">{t(row.labelKey)}</span>
                      <span className="font-semibold text-text" dir="ltr">
                        {row.unit}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              {savedNotice ? (
                <div
                  role="status"
                  className="rounded-xl bg-mint px-4 py-3 text-[13px] font-medium text-pri"
                >
                  {t("unitsPage.saved")}
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-3">
                <FieldError message={formError ?? undefined} />
                <Button type="submit" className={primaryBtn} disabled={saving}>
                  {saving ? t("unitsPage.saving") : t("unitsPage.save")}
                </Button>
              </div>
            </form>
          ) : null}
        </section>
      </div>
    </div>
  )
}
