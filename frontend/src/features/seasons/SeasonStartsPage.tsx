import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { ApiError, apiSend } from "../../lib/api"
import { canAdd } from "../../lib/access"
import { activeLang } from "../blocks/types"
import { formatMediumDate } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass, primaryBtn } from "../weather/ui"
import { DEFAULT_START, seasonText, seasonStartsKey, useSeasonStarts, type SeasonStarts } from "./seasons"

type Row = { month: number; day: number }

function monthName(month: number, lang: string): string {
  return new Intl.DateTimeFormat(`${lang}-u-nu-latn`, { month: "long", timeZone: "UTC" }).format(
    new Date(Date.UTC(2028, month - 1, 1)),
  )
}

function daysIn(month: number): number {
  return new Date(Date.UTC(2028, month, 0)).getUTCDate() // 2028: 29 February exists
}

/**
 * Settings › Seasons (D-142): the farmer sets, for each crop, the day its season starts.
 * A crop left on the default starts on 1 September. Seasons are named by the year they end.
 */
export function SeasonStartsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId, access } = useAuth()
  const farmId = currentFarmId
  const queryClient = useQueryClient()
  const query = useSeasonStarts(farmId)
  const [rows, setRows] = useState<Record<string, Row>>({})
  const [showAll, setShowAll] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<"saved" | "error" | null>(null)
  const mayEdit = canAdd(access, "farm_settings")

  useEffect(() => {
    if (query.data === undefined) return
    setRows(Object.fromEntries(query.data.crops.map((crop) => [crop.crop_id, { month: crop.month, day: crop.day }])))
  }, [query.data])

  if (farmId === null) return null
  if (query.isError) return <LoadError onRetry={() => void query.refetch()} />
  if (query.data === undefined) return <PageSkeleton />
  const data = query.data
  const shown = data.crops.filter((crop) => showAll || crop.on_farm)

  function change(cropId: string, next: Partial<Row>) {
    setNotice(null)
    setRows((current) => {
      const row = { ...(current[cropId] ?? DEFAULT_START), ...next }
      row.day = Math.min(row.day, daysIn(row.month))
      return { ...current, [cropId]: row }
    })
  }

  async function save() {
    setSaving(true)
    setNotice(null)
    try {
      const crops = Object.entries(rows)
        .filter(([, row]) => row.month !== DEFAULT_START.month || row.day !== DEFAULT_START.day)
        .map(([crop_id, row]) => ({ crop_id, month: row.month, day: row.day }))
      const updated = await apiSend<SeasonStarts>("PUT", `/v1/farms/${farmId}/season-starts`, { crops })
      queryClient.setQueryData(seasonStartsKey(farmId), updated)
      // Every screen that groups by season reads again.
      void queryClient.invalidateQueries({
        predicate: (q) => q.queryKey[0] !== "season-starts" && q.queryKey[0] !== "me",
      })
      setNotice("saved")
    } catch (error: unknown) {
      setNotice("error")
      if (error instanceof ApiError) void query.refetch()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader crumb={t("settings.crumb")} title={t("seasons.title")} sub={t("seasons.sub")} />
      <section className={cardClass}>
        <p className="text-[13px] text-mut">
          {t("seasons.explain", { example: seasonText(2027) })}
        </p>
        <div className="mt-3 flex flex-col divide-y divide-line" data-testid="season-starts">
          {shown.map((crop) => {
            const row = rows[crop.crop_id] ?? { month: crop.month, day: crop.day }
            const name = crop.crop_name[lang] ?? crop.crop_name.fr ?? crop.crop_code
            const isDefault = row.month === DEFAULT_START.month && row.day === DEFAULT_START.day
            return (
              <div key={crop.crop_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                <div className="min-w-[160px] flex-1">
                  <p className="text-[14px] font-semibold">{name}</p>
                  <p className="text-[12px] text-mut">
                    {t("seasons.currentLine", {
                      season: seasonText(crop.current, { month: crop.month, day: crop.day }),
                      from: formatMediumDate(crop.current_start, lang),
                      to: formatMediumDate(crop.current_end, lang),
                    })}
                  </p>
                </div>
                <label className="flex items-center gap-2 text-[13px]">
                  <span className="text-mut">{t("seasons.startsOn")}</span>
                  <select
                    className="h-9 rounded-[10px] border border-[#C7D2C9] bg-white px-2 text-[13px]"
                    aria-label={t("seasons.day")}
                    value={row.day}
                    disabled={!mayEdit}
                    onChange={(event) => change(crop.crop_id, { day: Number(event.target.value) })}
                  >
                    {Array.from({ length: daysIn(row.month) }, (_, i) => i + 1).map((day) => (
                      <option key={day} value={day}>
                        {day}
                      </option>
                    ))}
                  </select>
                  <select
                    className="h-9 rounded-[10px] border border-[#C7D2C9] bg-white px-2 text-[13px]"
                    aria-label={t("seasons.month")}
                    value={row.month}
                    disabled={!mayEdit}
                    onChange={(event) => change(crop.crop_id, { month: Number(event.target.value) })}
                  >
                    {Array.from({ length: 12 }, (_, i) => i + 1).map((month) => (
                      <option key={month} value={month}>
                        {monthName(month, lang)}
                      </option>
                    ))}
                  </select>
                </label>
                <span
                  className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${
                    isDefault ? "bg-[#E5E7EB] text-mut" : "bg-mint text-pri"
                  }`}
                >
                  {isDefault ? t("seasons.default") : t("seasons.entered")}
                </span>
              </div>
            )
          })}
          {shown.length === 0 ? <p className="py-4 text-[13px] text-mut">{t("seasons.noCrops")}</p> : null}
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            className="text-[13px] font-semibold text-pri"
            onClick={() => setShowAll((value) => !value)}
          >
            {showAll ? t("seasons.onlyFarm") : t("seasons.showAll")}
          </button>
          <div className="flex items-center gap-3">
            {notice === "saved" ? <span className="text-[13px] font-semibold text-pri">{t("seasons.saved")}</span> : null}
            {notice === "error" ? <span role="alert" className="text-[13px] text-red">{t("seasons.error")}</span> : null}
            {mayEdit ? (
              <button type="button" className={`${primaryBtn} disabled:opacity-50`} disabled={saving} onClick={() => void save()}>
                {saving ? t("seasons.saving") : t("seasons.save")}
              </button>
            ) : null}
          </div>
        </div>
      </section>
    </div>
  )
}
