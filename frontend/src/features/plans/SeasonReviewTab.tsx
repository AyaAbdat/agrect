import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import type { BlockListItem } from "../blocks/types"
import { asNumber, formatMediumDate } from "../weather/format"
import { LoadError, PageSkeleton, cardClass, primaryBtn } from "../weather/ui"
import { seasonText, type SeasonStart } from "../seasons/seasons"

type Review = {
  has_plan: boolean
  yield_kg_ha: string | null
  target_yield_kg_ha: string | null
  marketable_pct: string | null
  water_m3_ha: string | null
  treatments: number
  deviations: {
    week_start: string | null
    field: string
    plan: string | null
    actual: string | null
    why: string
  }[]
  next_season_plan_exists: boolean
}

export function SeasonReviewTab({
  block,
  currentYear,
  seasonStart,
  lang,
}: {
  block: BlockListItem | null
  currentYear: number
  seasonStart: SeasonStart
  lang: string
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [year, setYear] = useState(currentYear)
  const [message, setMessage] = useState<string | null>(null)
  const blockId = block?.id ?? null
  const reviewQuery = useQuery({
    queryKey: ["season-review", blockId, year],
    queryFn: () => apiGet<Review>(`/v1/blocks/${blockId}/season-review?season_year=${year}`),
    enabled: blockId !== null,
  })

  if (blockId === null) {
    return (
      <section className={`${cardClass} py-14 text-center`}>
        <p className="text-[16px] font-bold">{t("plans.chooseBlockTitle")}</p>
        <p className="text-[13px] text-mut">{t("plans.chooseBlockSub")}</p>
      </section>
    )
  }
  if (reviewQuery.isPending) return <PageSkeleton />
  if (reviewQuery.isError) return <LoadError onRetry={() => void reviewQuery.refetch()} />
  const review = reviewQuery.data
  const num = (value: string | null, decimals: number) => formatNumber(asNumber(value), decimals, lang)

  async function startNext() {
    setMessage(null)
    try {
      await apiSend("POST", `/v1/blocks/${blockId}/crop-plan`, {
        season_year: year + 1,
        start: review.has_plan ? "copy_last" : "stages",
      })
      setMessage("plans.season.nextCreated")
      void queryClient.invalidateQueries({ queryKey: ["season-review", blockId] })
      void queryClient.invalidateQueries({ queryKey: ["crop-plan", blockId] })
    } catch {
      setMessage("plans.errors.save")
    }
  }

  const tiles = [
    {
      label: t("plans.season.yield"),
      value: num(review.yield_kg_ha, 0),
      unit: t("records.kgHa"),
      note:
        review.target_yield_kg_ha !== null
          ? t("plans.season.target", { value: num(review.target_yield_kg_ha, 0) })
          : t("plans.season.noTarget"),
    },
    { label: t("plans.season.marketable"), value: num(review.marketable_pct, 1), unit: "%" },
    { label: t("plans.season.water"), value: num(review.water_m3_ha, 0), unit: "m³/ha" },
    { label: t("plans.season.treatments"), value: String(review.treatments), unit: "" },
  ]

  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-2">
        {[currentYear - 1, currentYear].map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => setYear(option)}
            className={`h-8 rounded-full px-3 text-[12px] font-semibold ${
              year === option ? "bg-pri text-white" : "border border-line bg-white"
            }`}
            dir="ltr"
          >
            {seasonText(option, seasonStart)}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-4 gap-3">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-xl bg-white/70 p-3">
            <p className="flex items-center gap-2 text-[12px] text-mut">
              {tile.label}
              <span className="rounded-full bg-mint px-2 py-0.5 text-[12px] font-semibold text-pri">
                {t("weather.calculated")}
              </span>
            </p>
            <p className="mt-1 text-[20px] font-bold" dir="ltr">
              {tile.value} <span className="text-[12px] font-normal text-mut">{tile.unit}</span>
            </p>
            {tile.note !== undefined ? <p className="text-[12px] text-mut">{tile.note}</p> : null}
          </div>
        ))}
      </div>
      <section className={cardClass}>
        <h2 className="mb-3 text-[15px] font-bold">{t("plans.season.deviationsTitle")}</h2>
        {review.deviations.length === 0 ? (
          <p className="py-6 text-center text-[13px] text-mut">{t("plans.season.noDeviations")}</p>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start">{t("plans.season.week")}</th>
                <th className="py-2 pe-3 text-start">{t("plans.season.what")}</th>
                <th className="py-2 pe-3 text-start">{t("plans.season.plan")}</th>
                <th className="py-2 pe-3 text-start">{t("plans.season.changedTo")}</th>
                <th className="py-2 text-start">{t("plans.season.why")}</th>
              </tr>
            </thead>
            <tbody>
              {review.deviations.map((row, index) => (
                <tr key={`${row.field}-${index}`} className="border-b border-line last:border-b-0">
                  <td className="py-2.5 pe-3">
                    {row.week_start === null ? "—" : formatMediumDate(row.week_start, lang)}
                  </td>
                  <td className="py-2.5 pe-3">{t(`plans.deviations.fields.${row.field}`)}</td>
                  <td className="py-2.5 pe-3" dir="ltr">{row.plan ?? "—"}</td>
                  <td className="py-2.5 pe-3" dir="ltr">{row.actual ?? "—"}</td>
                  <td className="py-2.5">{row.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <div className="flex items-center justify-end gap-3">
        {message !== null ? <p className="text-[12px] text-mut">{t(message)}</p> : null}
        <button
          type="button"
          className={primaryBtn}
          disabled={review.next_season_plan_exists}
          onClick={() => void startNext()}
        >
          {review.next_season_plan_exists ? t("plans.season.nextExists") : t("plans.season.startNext")}
        </button>
      </div>
    </div>
  )
}
