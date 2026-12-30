import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams } from "react-router"
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import {
  UNIT_MM,
  UNIT_RADIATION_W_M2,
  UNIT_RH_PERCENT,
  UNIT_TEMP_C,
  UNIT_VPD_KPA,
  UNIT_WIND_M_S,
} from "../../lib/units"
import { activeLang } from "../blocks/types"
import type { FarmClock } from "../soilwater/types"
import { asNumber, farmToday } from "./format"
import { ChoiceChip, LoadError, PageHeader, PageSkeleton, cardClass, outlineBtn, primaryBtn } from "./ui"
import { seasonBounds, seasonOf } from "../seasons/seasons"

type Stats = { count: number; min: string | null; max: string | null; mean: string | null }
type Series = {
  parameter: string
  points: { ts: string; value: string; is_forecast: boolean }[]
  recorded: Stats
  forecast: Stats
}
type Span = "day" | "week" | "season"

const UNIT: Record<string, string> = {
  temp_c: UNIT_TEMP_C,
  rh_pct: UNIT_RH_PERCENT,
  rain_mm: UNIT_MM,
  wind_ms: UNIT_WIND_M_S,
  gust_ms: UNIT_WIND_M_S,
  rad_wm2: UNIT_RADIATION_W_M2,
  et0_mm: UNIT_MM,
  dewpoint_c: UNIT_TEMP_C,
  vpd_kpa: UNIT_VPD_KPA,
}
const DIGITS: Record<string, number> = { rh_pct: 0, rad_wm2: 0, vpd_kpa: 2, et0_mm: 2 }

function shift(day: string, days: number): string {
  const d = new Date(`${day}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

function range(anchor: string, span: Span): { from: string; to: string } {
  if (span === "day") return { from: anchor, to: anchor }
  if (span === "week") return { from: shift(anchor, -6), to: anchor }
  // Season: from the start of this farm season (September, D-142) to the anchor day.
  return { from: seasonBounds(seasonOf(anchor)).from, to: anchor }
}

export function ParameterDetailPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId = "", parameter = "temp_c" } = useParams()
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const [span, setSpan] = useState<Span>("day")
  const [offset, setOffset] = useState(0)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== "",
  })
  const today = farmQuery.data !== undefined ? farmToday(farmQuery.data.timezone) : null
  const step = span === "day" ? 1 : span === "week" ? 7 : 365
  const anchor = today === null ? null : shift(today, span === "day" ? offset : offset * step)
  const window = anchor === null ? null : range(span === "day" && offset === 0 ? today ?? anchor : anchor, span)
  const to = window === null ? null : span === "day" && offset === 0 ? shift(window.to, 2) : window.to

  const seriesQuery = useQuery({
    queryKey: ["weather-hourly", farmId, parameter, window?.from, to],
    queryFn: () =>
      apiGet<Series>(
        `/v1/farms/${farmId}/weather/hourly?parameter=${parameter}&from=${window?.from}&to=${to}`,
      ),
    enabled: window !== null && to !== null,
  })

  if (farmQuery.isPending) return <PageSkeleton />
  if (farmQuery.isError) return <LoadError onRetry={() => void farmQuery.refetch()} />
  const unit = UNIT[parameter] ?? ""
  const digits = DIGITS[parameter] ?? 1
  const tz = farmQuery.data.timezone
  const data = (seriesQuery.data?.points ?? []).map((point) => ({
    ts: point.ts,
    label: new Intl.DateTimeFormat(`${lang}-u-nu-latn`, {
      timeZone: tz,
      day: "2-digit",
      month: "2-digit",
      hour: span === "season" ? undefined : "2-digit",
    }).format(new Date(point.ts)),
    recorded: point.is_forecast ? null : asNumber(point.value),
    forecast: point.is_forecast ? asNumber(point.value) : null,
  }))
  const stat = (value: string | null) => formatNumber(asNumber(value), digits, lang)

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("nav.weather")}
        title={t(`weatherParam.names.${parameter}`)}
        sub={t("weatherParam.unit", { unit })}
        actions={
          <>
            <Link to={`/blocks/${blockId}/weather`} className={`inline-flex items-center ${outlineBtn}`}>
              {t("weatherParam.back")}
            </Link>
            <Link to={`/blocks/${blockId}/weather/alerts`} className={`inline-flex items-center ${primaryBtn}`}>
              {t("weatherParam.createAlert")}
            </Link>
          </>
        }
      />
      <div className="flex items-center gap-2">
        {(["day", "week", "season"] as Span[]).map((key) => (
          <ChoiceChip
            key={key}
            selected={span === key}
            onClick={() => {
              setSpan(key)
              setOffset(0)
            }}
          >
            {t(`weatherParam.span.${key}`)}
          </ChoiceChip>
        ))}
        <button type="button" className={`${outlineBtn} h-8 px-3`} onClick={() => setOffset(offset - 1)}>
          ‹
        </button>
        <button
          type="button"
          className={`${outlineBtn} h-8 px-3`}
          disabled={offset >= 0}
          onClick={() => setOffset(Math.min(0, offset + 1))}
        >
          ›
        </button>
        {window !== null ? (
          <span className="text-[12px] text-mut" dir="ltr">
            {window.from} → {to}
          </span>
        ) : null}
      </div>
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t(`weatherParam.names.${parameter}`)}</h2>
        <p className="mb-3 text-[12px] text-mut">{t("weatherParam.recordedAndForecast")}</p>
        {seriesQuery.isError ? (
          <LoadError onRetry={() => void seriesQuery.refetch()} />
        ) : data.length === 0 ? (
          <div className="flex h-[280px] flex-col items-center justify-center rounded-xl bg-[#F9FAFB] text-center">
            <p className="font-semibold text-mut">{t("weatherParam.noData")}</p>
            <p className="text-[12px] text-mut">{t("weatherParam.hoverHint")}</p>
          </div>
        ) : (
          <div dir="ltr" className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#EEF0EE" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={24} />
                <YAxis tick={{ fontSize: 11 }} width={44} />
                <Tooltip
                  formatter={(value) => `${formatNumber(Number(value), digits, lang)} ${unit}`}
                />
                <Line
                  type="monotone"
                  dataKey="recorded"
                  name={t("weatherParam.recorded")}
                  stroke="#1F4D3A"
                  dot={false}
                  connectNulls={false}
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  name={t("weatherParam.forecast")}
                  stroke="#2563EB"
                  strokeDasharray="4 3"
                  dot={false}
                  connectNulls={false}
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
      <div className="grid grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] gap-4">
        <section className={cardClass}>
          <h2 className="mb-2 text-[15px] font-bold">{t("weatherParam.series")}</h2>
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 text-start">{t("weatherParam.series")}</th>
                <th className="py-2 text-start">{t("weatherParam.unitCol")}</th>
                <th className="py-2 text-start">{t("weatherParam.min")}</th>
                <th className="py-2 text-start">{t("weatherParam.max")}</th>
                <th className="py-2 text-start">{t("weatherParam.mean")}</th>
              </tr>
            </thead>
            <tbody>
              {(["recorded", "forecast"] as const).map((key) => {
                const row = seriesQuery.data?.[key]
                return (
                  <tr key={key} className="border-b border-line last:border-b-0">
                    <td className="py-2.5">{t(`weatherParam.${key}`)}</td>
                    <td className="py-2.5" dir="ltr">{unit}</td>
                    <td className="py-2.5" dir="ltr">{row ? stat(row.min) : "—"}</td>
                    <td className="py-2.5" dir="ltr">{row ? stat(row.max) : "—"}</td>
                    <td className="py-2.5" dir="ltr">{row ? stat(row.mean) : "—"}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
        <section className={cardClass}>
          <h2 className="mb-2 text-[15px] font-bold">{t("weatherParam.sourcesTitle")}</h2>
          <p className="text-[12px] text-mut">{t("weatherParam.sourcesText")}</p>
        </section>
      </div>
    </div>
  )
}
