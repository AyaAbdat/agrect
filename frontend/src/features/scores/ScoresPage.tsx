import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang } from "../blocks/types"
import { asNumber, formatAxisDate, formatMediumDate } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass } from "../weather/ui"

type Band = "green" | "amber" | "red" | "none"
type Parts = { score: string | null; water: string | null; soil: string | null; crop: string | null; band: Band }
type Scores = {
  today: string
  from_week: string
  to_week: string
  farm: Parts
  blocks: (Parts & { block_id: string; name: string; area_ha: string | null; has_plan: boolean })[]
  weeks: (Parts & { week_start: string })[]
}

const BAND_TEXT: Record<Band, string> = {
  green: "text-[#166534]",
  amber: "text-[#B45309]",
  red: "text-[#B91C1C]",
  none: "text-mut",
}

function bandOf(value: string | null): Band {
  const n = asNumber(value)
  if (n === null) return "none"
  if (n >= 80) return "green"
  if (n >= 65) return "amber"
  return "red"
}

export function ScoresPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const query = useQuery({
    queryKey: ["scores", farmId],
    queryFn: () => apiGet<Scores>(`/v1/farms/${farmId}/scores`),
    enabled: farmId !== "",
  })
  if (query.isPending) return <PageSkeleton />
  if (query.isError) return <LoadError onRetry={() => void query.refetch()} />
  const data = query.data
  const fmt = (value: string | null) => {
    const n = asNumber(value)
    return n === null ? "—" : formatNumber(n, 0, lang)
  }
  const tiles: { key: keyof Omit<Parts, "band">; label: string }[] = [
    { key: "score", label: t("scores.farmScore") },
    { key: "water", label: t("scores.water") },
    { key: "soil", label: t("scores.soil") },
    { key: "crop", label: t("scores.crop") },
  ]
  const chart = data.weeks.map((week) => ({
    label: formatAxisDate(week.week_start, lang),
    score: asNumber(week.score),
    water: asNumber(week.water),
    soil: asNumber(week.soil),
    crop: asNumber(week.crop),
  }))
  const hasTrend = data.weeks.some((week) => week.score !== null)

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("scores.crumb")}
        title={t("scores.title")}
        sub={t("scores.sub", {
          from: formatMediumDate(data.from_week, lang),
          to: formatMediumDate(data.to_week, lang),
        })}
      />
      <div className="grid grid-cols-4 gap-4">
        {tiles.map((tile) => (
          <div key={tile.key} className={cardClass}>
            <p className="text-[12px] text-mut">{tile.label}</p>
            <p className={`mt-1 text-[28px] font-bold ${BAND_TEXT[bandOf(data.farm[tile.key])]}`} dir="ltr">
              {fmt(data.farm[tile.key])}
            </p>
            {tile.key === "score" ? <p className="text-[11px] text-mut">0–100</p> : null}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-4">
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">{t("scores.trend")}</h2>
          {!hasTrend ? (
            <div className="flex h-[240px] flex-col items-center justify-center rounded-xl bg-[#F9FAFB] text-center text-mut">
              <p className="font-semibold">{t("scores.noData")}</p>
              <p className="text-[12px]">{t("scores.noDataHint")}</p>
            </div>
          ) : (
            <div dir="ltr" className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chart} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="#EEF0EE" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} width={32} />
                  <Tooltip formatter={(value) => formatNumber(Number(value), 0, lang)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line dataKey="score" name={t("scores.farmScore")} stroke="#1F4D3A" strokeWidth={2.5} connectNulls />
                  <Line dataKey="water" name={t("scores.water")} stroke="#2563EB" strokeWidth={1.5} connectNulls dot={false} />
                  <Line dataKey="soil" name={t("scores.soil")} stroke="#B45309" strokeWidth={1.5} connectNulls dot={false} />
                  <Line dataKey="crop" name={t("scores.crop")} stroke="#7C3AED" strokeWidth={1.5} connectNulls dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
        <section className={cardClass}>
          <h2 className="mb-2 text-[15px] font-bold">{t("scores.perBlock")}</h2>
          <table className="w-full text-[13px]">
            <thead className="text-[11px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 text-start">{t("scores.block")}</th>
                <th className="py-2 text-start">{t("scores.water")}</th>
                <th className="py-2 text-start">{t("scores.soil")}</th>
                <th className="py-2 text-start">{t("scores.crop")}</th>
                <th className="py-2 text-start">{t("scores.score")}</th>
              </tr>
            </thead>
            <tbody>
              {data.blocks.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-4 text-center font-semibold">{t("scores.noBlocks")}</td>
                </tr>
              ) : (
                data.blocks.map((row) => (
                  <tr key={row.block_id} className="border-b border-line last:border-b-0">
                    <td className="py-2.5">
                      <Link to={`/plans?block_id=${row.block_id}`} className="font-semibold text-pri">
                        {row.name}
                      </Link>
                      {!row.has_plan ? <p className="text-[11px] text-mut">{t("scores.noPlan")}</p> : null}
                    </td>
                    {(["water", "soil", "crop", "score"] as const).map((key) => (
                      <td key={key} className={`py-2.5 ${key === "score" ? "font-bold" : ""} ${BAND_TEXT[bandOf(row[key])]}`} dir="ltr">
                        {fmt(row[key])}
                      </td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </section>
      </div>
      <section className={`${cardClass} text-[12px] text-mut`}>
        <p className="mb-1 font-semibold">{t("scores.howTitle")}</p>
        <p>{t("scores.howWater")}</p>
        <p>{t("scores.howCrop")}</p>
        <p>{t("scores.howSoil")}</p>
        <p>{t("scores.howFarm")}</p>
        <p className="mt-1">{t("scores.colours")}</p>
      </section>
    </div>
  )
}
