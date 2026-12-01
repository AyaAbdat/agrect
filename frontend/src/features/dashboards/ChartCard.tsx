import { useQuery } from "@tanstack/react-query"
import { useMemo } from "react"
import { useTranslation } from "react-i18next"
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { sourceBadgeClass, sourceKey } from "../journal/display"
import { formatMediumDate } from "../weather/format"
import { cardClass, outlineBtn } from "../weather/ui"
import {
  buildChartRows,
  formatRangeSubtitle,
  formatSeriesValue,
  hasIsolatedPoint,
  isBarMetric,
  metricLabel,
  resolveChartRange,
  unitLabel,
  type ChartDatum,
} from "./helpers"
import type {
  ChartSeriesSpec,
  DashboardChart,
  MetricOption,
  SeriesResponse,
  SeriesSource,
} from "./types"

const COLOR_PRIMARY = "#1B4332"
const COLOR_SECONDARY = "#2563EB"
const TICK_STYLE = { fontSize: 11, fill: "#6B7280" }

function axisTick(value: number | string, lang: string): string {
  const parsed = typeof value === "number" ? value : Number(value)
  return formatNumber(Number.isFinite(parsed) ? parsed : null, 0, lang)
}

function seriesQueryPath(
  farmId: string,
  spec: ChartSeriesSpec,
  from: string,
  to: string,
): string {
  const params = new URLSearchParams({
    metric: spec.metric,
    from,
    to,
  })
  if (spec.block_id !== null && spec.block_id !== "") {
    params.set("block_id", spec.block_id)
  }
  return `/v1/farms/${farmId}/series?${params.toString()}`
}

function TooltipSourceTag({ source }: { source: SeriesSource | null }) {
  const { t } = useTranslation()
  if (source === null) return null
  if (source === "calculated_unverified") {
    return (
      <span className="shrink-0 rounded-full bg-[#FEF3C7] px-1.5 py-0.5 text-[10px] font-semibold text-amb">
        {t("dashboards.sourceUnverified")}
      </span>
    )
  }
  return (
    <span
      className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${sourceBadgeClass(source)}`}
    >
      {t(sourceKey(source))}
    </span>
  )
}

export function ChartCard({
  farmId,
  chart,
  todayIso,
  lang,
  metricsByCode,
  blockNameById,
  onEdit,
  onDelete,
}: {
  farmId: string
  chart: DashboardChart
  todayIso: string
  lang: string
  metricsByCode: Map<string, MetricOption>
  blockNameById: Map<string, string>
  onEdit: (chart: DashboardChart) => void
  onDelete: (chart: DashboardChart) => void
}) {
  const { t } = useTranslation()

  const resolvedRange = useMemo(
    () => resolveChartRange(chart.range, todayIso),
    [chart.range, todayIso],
  )

  const spec0 = chart.series[0] ?? null
  const spec1 = chart.series[1] ?? null

  const query0 = useQuery({
    queryKey: [
      "series",
      farmId,
      spec0?.metric ?? null,
      spec0?.block_id ?? null,
      resolvedRange.from,
      resolvedRange.to,
    ],
    queryFn: () =>
      apiGet<SeriesResponse>(
        seriesQueryPath(farmId, spec0!, resolvedRange.from, resolvedRange.to),
      ),
    enabled: spec0 !== null,
  })

  const query1 = useQuery({
    queryKey: [
      "series",
      farmId,
      spec1?.metric ?? null,
      spec1?.block_id ?? null,
      resolvedRange.from,
      resolvedRange.to,
    ],
    queryFn: () =>
      apiGet<SeriesResponse>(
        seriesQueryPath(farmId, spec1!, resolvedRange.from, resolvedRange.to),
      ),
    enabled: spec1 !== null,
  })

  const isLoading =
    (spec0 !== null && query0.isPending) || (spec1 !== null && query1.isPending)
  const isError =
    (spec0 !== null && query0.isError) || (spec1 !== null && query1.isError)

  const unit0 =
    query0.data?.unit ?? (spec0 !== null ? (metricsByCode.get(spec0.metric)?.unit ?? null) : null)
  const unit1 =
    query1.data?.unit ?? (spec1 !== null ? (metricsByCode.get(spec1.metric)?.unit ?? null) : null)

  const hasSecondAxis =
    spec1 !== null &&
    unitLabel(unit0, t) !== unitLabel(unit1, t)

  const rows = useMemo(
    () =>
      buildChartRows(
        resolvedRange.from,
        resolvedRange.to,
        query0.data?.points ?? [],
        query1.data?.points ?? [],
        lang,
      ),
    [resolvedRange.from, resolvedRange.to, query0.data?.points, query1.data?.points, lang],
  )

  const hasAnyData = useMemo(
    () => rows.some((row) => row.v0 !== null || row.v1 !== null),
    [rows],
  )

  const isolated0 = useMemo(
    () => hasIsolatedPoint(rows.map((row) => row.v0)),
    [rows],
  )
  const isolated1 = useMemo(
    () => hasIsolatedPoint(rows.map((row) => row.v1)),
    [rows],
  )

  function seriesDisplayName(spec: ChartSeriesSpec): string {
    const name = metricLabel(spec.metric, t)
    if (spec.block_id !== null && spec.block_id !== "") {
      const blockName = blockNameById.get(spec.block_id)
      if (blockName !== undefined) return `${name} · ${blockName}`
    }
    return name
  }

  function legendLabel(spec: ChartSeriesSpec, unit: string | null): string {
    const base = seriesDisplayName(spec)
    const u = unitLabel(unit, t)
    return u === "" ? base : `${base} (${u})`
  }

  const bar0 = spec0 !== null && isBarMetric(spec0.metric)
  const bar1 = spec1 !== null && isBarMetric(spec1.metric)
  const subtitle = formatRangeSubtitle(chart.range, resolvedRange, lang, t)

  return (
    <section className={`${cardClass} flex flex-col gap-3 p-5`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate text-[15px] font-bold text-text">{chart.title}</h2>
          <p className="mt-0.5 text-[12px] text-mut">{subtitle}</p>
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger
            className="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-[16px] text-mut hover:bg-[#F3F5F3]"
            aria-label={t("dashboards.cardMenu")}
          >
            ⋯
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => onEdit(chart)}>
              {t("dashboards.edit")}
            </DropdownMenuItem>
            <DropdownMenuItem
              variant="destructive"
              onClick={() => onDelete(chart)}
            >
              {t("dashboards.delete")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {spec0 !== null ? (
        <div className="flex flex-wrap gap-3 text-[11px] text-mut">
          <span className="inline-flex items-center gap-1.5">
            <span
              className={bar0 ? "inline-block size-2.5 rounded-[2px]" : "inline-block h-0.5 w-4"}
              style={{
                background: COLOR_PRIMARY,
                opacity: bar0 ? 0.65 : 1,
              }}
            />
            {legendLabel(spec0, unit0)}
          </span>
          {spec1 !== null ? (
            <span className="inline-flex items-center gap-1.5">
              <span
                className={bar1 ? "inline-block size-2.5 rounded-[2px]" : "inline-block h-0.5 w-4"}
                style={{
                  background: COLOR_SECONDARY,
                  opacity: bar1 ? 0.65 : 1,
                }}
              />
              {legendLabel(spec1, unit1)}
            </span>
          ) : null}
        </div>
      ) : null}

      {isLoading ? (
        <div className="h-[220px] w-full animate-pulse rounded-xl bg-[#E5E7EB]" />
      ) : isError ? (
        <div className="flex h-[220px] flex-col items-center justify-center gap-2 text-center">
          <p className="text-[13px] text-mut">{t("common.loadError")}</p>
          <button
            type="button"
            className={outlineBtn}
            onClick={() => {
              if (spec0 !== null) void query0.refetch()
              if (spec1 !== null) void query1.refetch()
            }}
          >
            {t("common.retry")}
          </button>
        </div>
      ) : !hasAnyData ? (
        <div className="flex h-[220px] items-center justify-center text-[13px] text-mut">
          {t("dashboards.noDataInRange")}
        </div>
      ) : (
        <div dir="ltr" className="h-[220px] w-full">
          <ResponsiveContainer
            width="100%"
            height="100%"
            minWidth={0}
            initialDimension={{ width: 480, height: 220 }}
          >
            <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#E5E7EB" />
              <XAxis
                dataKey="label"
                tick={TICK_STYLE}
                tickLine={false}
                axisLine={false}
                minTickGap={24}
              />
              <YAxis
                yAxisId="left"
                tick={TICK_STYLE}
                tickLine={false}
                axisLine={false}
                width={40}
                tickFormatter={(value: number) => axisTick(value, lang)}
              />
              {hasSecondAxis ? (
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tick={TICK_STYLE}
                  tickLine={false}
                  axisLine={false}
                  width={40}
                  tickFormatter={(value: number) => axisTick(value, lang)}
                />
              ) : null}
              <Tooltip
                content={(props) => {
                  const row = props.payload?.[0]?.payload as ChartDatum | undefined
                  if (!props.active || row === undefined) return null
                  return (
                    <div
                      dir={lang === "ar" ? "rtl" : "ltr"}
                      className="rounded-lg border border-line bg-white px-3 py-2 text-[12px] shadow-sm"
                    >
                      <p className="mb-1.5 font-semibold text-text">
                        {formatMediumDate(row.date, lang)}
                      </p>
                      <div className="flex flex-col gap-1">
                        {spec0 !== null ? (
                          <div className="flex items-center justify-between gap-3">
                            <span className="text-mut">{seriesDisplayName(spec0)}</span>
                            <span className="inline-flex items-center gap-1.5 font-semibold text-text">
                              <span>{formatSeriesValue(row.v0, unit0, lang, t)}</span>
                              <TooltipSourceTag source={row.s0} />
                            </span>
                          </div>
                        ) : null}
                        {spec1 !== null ? (
                          <div className="flex items-center justify-between gap-3">
                            <span className="text-mut">{seriesDisplayName(spec1)}</span>
                            <span className="inline-flex items-center gap-1.5 font-semibold text-text">
                              <span>{formatSeriesValue(row.v1, unit1, lang, t)}</span>
                              <TooltipSourceTag source={row.s1} />
                            </span>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  )
                }}
              />
              {spec0 !== null ? (
                bar0 ? (
                  <Bar
                    yAxisId="left"
                    dataKey="v0"
                    fill={COLOR_PRIMARY}
                    fillOpacity={0.5}
                    maxBarSize={14}
                    isAnimationActive={false}
                  />
                ) : (
                  <Line
                    yAxisId="left"
                    dataKey="v0"
                    stroke={COLOR_PRIMARY}
                    strokeWidth={2}
                    dot={isolated0 ? { r: 2.5 } : false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                )
              ) : null}
              {spec1 !== null ? (
                bar1 ? (
                  <Bar
                    yAxisId={hasSecondAxis ? "right" : "left"}
                    dataKey="v1"
                    fill={COLOR_SECONDARY}
                    fillOpacity={0.5}
                    maxBarSize={14}
                    isAnimationActive={false}
                  />
                ) : (
                  <Line
                    yAxisId={hasSecondAxis ? "right" : "left"}
                    dataKey="v1"
                    stroke={COLOR_SECONDARY}
                    strokeWidth={2}
                    dot={isolated1 ? { r: 2.5 } : false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                )
              ) : null}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  )
}
