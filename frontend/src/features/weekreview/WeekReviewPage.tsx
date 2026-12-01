import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Info } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useNavigate } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang } from "../blocks/types"
import { sourceBadgeClass, sourceKey } from "../journal/display"
import type { FarmClock } from "../soilwater/types"
import { asNumber, farmToday, formatAxisDate } from "../weather/format"
import { LoadError, PageHeader, cardClass, fieldClass } from "../weather/ui"
import type {
  WeekReviewBlock,
  WeekReviewMetric,
  WeekReviewResponse,
  WeekReviewSource,
  WeekReviewWater,
} from "./types"
import { buildLastCompleteWeeks, formatWeekRange } from "./weeks"

function SourceBadge({ kind }: { kind: WeekReviewSource | null }) {
  const { t } = useTranslation()
  if (kind === null) return null
  return (
    <span
      className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${sourceBadgeClass(kind)}`}
    >
      {t(sourceKey(kind))}
    </span>
  )
}

function Phase2Tag() {
  const { t } = useTranslation()
  return (
    <span className="shrink-0 rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[10px] font-semibold text-mut">
      {t("weekReview.phase2")}
    </span>
  )
}

function localizedStageName(
  names: Record<string, string> | null | undefined,
  fallback: string,
  lang: string,
): string {
  if (names === null || names === undefined) return fallback
  return names[lang] ?? names.en ?? names.fr ?? names.ar ?? fallback
}

function hasBlockWeekData(row: WeekReviewBlock): boolean {
  if (row.stages.confirmed.length > 0 || row.stages.next_predicted !== null) {
    return true
  }
  const metrics: WeekReviewMetric[] = [
    row.water.irrigation_mm,
    row.water.crop_water_use_mm,
    row.water.rain_mm,
    row.water.water_left_mm,
    row.water.water_left_pct_taw,
    row.water.irrigate_soon_days,
    row.harvest.kg,
    row.harvest.kg_ha,
  ]
  return metrics.some((metric) => metric.value !== null)
}

function distinctSources(sources: (WeekReviewSource | null)[]): WeekReviewSource[] {
  const out: WeekReviewSource[] = []
  for (const source of sources) {
    if (source !== null && !out.includes(source)) {
      out.push(source)
    }
  }
  return out
}

function WaterDetailsTip({ water, lang }: { water: WeekReviewWater; lang: string }) {
  const { t } = useTranslation()
  const missing = t("weekReview.notEnoughData")

  const rainVal = asNumber(water.rain_mm.value)
  const rainText =
    rainVal === null
      ? missing
      : t("weekReview.mmValue", { value: formatNumber(rainVal, 1, lang) })

  const leftMm = asNumber(water.water_left_mm.value)
  const leftPct = asNumber(water.water_left_pct_taw.value)
  let waterLeftText = missing
  if (leftMm !== null && leftPct !== null) {
    waterLeftText = t("weekReview.waterLeftWithPct", {
      mm: formatNumber(leftMm, 1, lang),
      pct: formatNumber(leftPct, 0, lang),
    })
  } else if (leftMm !== null) {
    waterLeftText = t("weekReview.mmValue", { value: formatNumber(leftMm, 1, lang) })
  } else if (leftPct !== null) {
    waterLeftText = t("weekReview.pctTawValue", { pct: formatNumber(leftPct, 0, lang) })
  }

  const soonDays = asNumber(water.irrigate_soon_days.value)
  const soonText = soonDays === null ? missing : formatNumber(soonDays, 0, lang)

  const waterLeftSource = water.water_left_mm.source ?? water.water_left_pct_taw.source

  return (
    <span
      className="group/tip relative inline-flex"
      onClick={(event) => event.stopPropagation()}
    >
      <button
        type="button"
        className="flex size-5 items-center justify-center rounded-full border border-line text-mut transition-colors hover:border-pri hover:text-pri focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-mint"
        aria-label={t("weekReview.waterDetailsLabel")}
      >
        <Info className="size-3" aria-hidden="true" />
      </button>
      <span
        role="tooltip"
        className="pointer-events-none absolute start-0 top-full z-30 mt-1.5 hidden w-64 rounded-xl border border-line bg-white p-3 text-[12px] leading-snug text-text shadow-md group-hover/tip:block group-focus-within/tip:block"
      >
        <span className="flex flex-col gap-1.5">
          <span className="flex items-center justify-between gap-2">
            <span className="text-mut">{t("weekReview.tooltipRain")}</span>
            <span className="inline-flex items-center gap-1 font-medium">
              <span>{rainText}</span>
              {rainVal !== null ? <SourceBadge kind={water.rain_mm.source} /> : null}
            </span>
          </span>
          <span className="flex items-center justify-between gap-2">
            <span className="text-mut">{t("weekReview.tooltipWaterLeft")}</span>
            <span className="inline-flex items-center gap-1 font-medium">
              <span>{waterLeftText}</span>
              {leftMm !== null || leftPct !== null ? (
                <SourceBadge kind={waterLeftSource} />
              ) : null}
            </span>
          </span>
          <span className="flex items-center justify-between gap-2">
            <span className="text-mut">{t("weekReview.tooltipIrrigateSoonDays")}</span>
            <span className="inline-flex items-center gap-1 font-medium">
              <span>{soonText}</span>
              {soonDays !== null ? (
                <SourceBadge kind={water.irrigate_soon_days.source} />
              ) : null}
            </span>
          </span>
        </span>
      </span>
    </span>
  )
}

export function WeekReviewPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const farmId = currentFarmId
  const [selectedWeekStart, setSelectedWeekStart] = useState<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })

  const todayIso = farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)
  const weekOptions = useMemo(
    () => (todayIso === null ? [] : buildLastCompleteWeeks(todayIso, 12)),
    [todayIso],
  )

  const activeWeekStart = useMemo(() => {
    if (weekOptions.length === 0) return null
    if (
      selectedWeekStart !== null &&
      weekOptions.some((option) => option.weekStart === selectedWeekStart)
    ) {
      return selectedWeekStart
    }
    return weekOptions[0]?.weekStart ?? null
  }, [selectedWeekStart, weekOptions])

  const reviewQuery = useQuery({
    queryKey: ["week-review", farmId, activeWeekStart],
    queryFn: () =>
      apiGet<WeekReviewResponse>(
        `/v1/farms/${farmId}/week-review?week_start=${activeWeekStart}`,
      ),
    enabled: farmId !== null && activeWeekStart !== null,
  })

  const blocks = useMemo(() => {
    const list = reviewQuery.data?.blocks ?? []
    return [...list].sort((left, right) => left.block.name.localeCompare(right.block.name, lang))
  }, [reviewQuery.data?.blocks, lang])

  const showRows = useMemo(
    () => blocks.length > 0 && blocks.some((row) => hasBlockWeekData(row)),
    [blocks],
  )

  if (farmId === null) return null

  const isLoading = farmQuery.isPending || reviewQuery.isPending
  const isError = farmQuery.isError || reviewQuery.isError

  function renderStageCell(row: WeekReviewBlock) {
    if (row.stages.confirmed.length > 0) {
      return (
        <div className="flex flex-col gap-1">
          {row.stages.confirmed.map((stage) => (
            <span
              key={`${stage.code}-${stage.date}`}
              className="inline-flex flex-wrap items-center gap-1.5"
            >
              <span className="font-medium text-text">
                {stage.code} · {localizedStageName(stage.names, stage.code, lang)}
              </span>
              <SourceBadge kind={stage.source} />
            </span>
          ))}
        </div>
      )
    }

    const next = row.stages.next_predicted
    if (next !== null) {
      const name = localizedStageName(next.names, next.code, lang)
      return (
        <span className="inline-flex flex-wrap items-center gap-1.5">
          <span className="text-text">
            {t("weekReview.nextStage", {
              name,
              date: formatAxisDate(next.date, lang),
            })}
          </span>
          <SourceBadge kind={next.source} />
        </span>
      )
    }

    return <span className="text-mut">—</span>
  }

  function renderWaterCell(row: WeekReviewBlock) {
    const appliedVal = asNumber(row.water.irrigation_mm.value)
    const useVal = asNumber(row.water.crop_water_use_mm.value)
    const missing = t("weekReview.notEnoughData")

    let valueNode
    if (appliedVal === null && useVal === null) {
      valueNode = <span className="text-mut">{missing}</span>
    } else if (appliedVal !== null && useVal !== null) {
      valueNode = (
        <span className="font-medium text-text">
          {t("weekReview.waterVsNeedValue", {
            applied: formatNumber(appliedVal, 1, lang),
            need: formatNumber(useVal, 1, lang),
          })}
        </span>
      )
    } else if (appliedVal !== null) {
      valueNode = (
        <span className="text-text">
          <span className="font-medium">
            {t("weekReview.mmValue", { value: formatNumber(appliedVal, 1, lang) })}
          </span>
          {" / "}
          <span className="text-mut">{missing}</span>
        </span>
      )
    } else {
      valueNode = (
        <span className="text-text">
          <span className="text-mut">{missing}</span>
          {" / "}
          <span className="font-medium">
            {t("weekReview.mmValue", { value: formatNumber(useVal, 1, lang) })}
          </span>
        </span>
      )
    }

    const sources = distinctSources([
      appliedVal !== null ? row.water.irrigation_mm.source : null,
      useVal !== null ? row.water.crop_water_use_mm.source : null,
    ])

    return (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        {valueNode}
        {sources.map((source) => (
          <SourceBadge key={source} kind={source} />
        ))}
        <WaterDetailsTip water={row.water} lang={lang} />
      </span>
    )
  }

  function renderHarvestCell(row: WeekReviewBlock) {
    const kgVal = asNumber(row.harvest.kg.value)
    const kgHaVal = asNumber(row.harvest.kg_ha.value)
    if (kgVal === null) {
      return <span className="text-mut">—</span>
    }
    const kgText = formatNumber(kgVal, 0, lang)
    const mainText =
      kgHaVal !== null
        ? t("weekReview.harvestWithYield", {
            kg: kgText,
            kgHa: formatNumber(kgHaVal, 0, lang),
          })
        : t("weekReview.harvestOnlyKg", { kg: kgText })
    const source = row.harvest.kg.source ?? row.harvest.kg_ha.source

    return (
      <div className="flex flex-col gap-0.5">
        <span className="inline-flex flex-wrap items-center gap-1.5">
          <span className="font-medium text-text">{mainText}</span>
          <SourceBadge kind={source} />
        </span>
        <span className="text-[11px] text-mut">{t("weekReview.forecastEmpty")}</span>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("weekReview.crumb")}
        title={t("nav.weekReview")}
        sub={t("weekReview.sub")}
        actions={
          <button
            type="button"
            disabled
            aria-disabled="true"
            title={t("weekReview.approveHint")}
            className="inline-flex h-9 cursor-not-allowed items-center gap-2 rounded-full border border-line bg-[#F3F5F3] px-4 text-[13px] font-semibold text-mut"
          >
            <span>{t("weekReview.approveAndPublish")}</span>
            <Phase2Tag />
          </button>
        }
      />

      <div className="max-w-[280px]">
        <label className="flex flex-col gap-1.5">
          <span className="text-[13px] font-semibold text-text">
            {t("weekReview.weekLabel")}
          </span>
          <select
            className={fieldClass}
            value={activeWeekStart ?? ""}
            disabled={weekOptions.length === 0}
            onChange={(event) => setSelectedWeekStart(event.target.value)}
            aria-label={t("weekReview.weekLabel")}
          >
            {weekOptions.length === 0 ? (
              <option value="">{t("weekReview.chooseWeek")}</option>
            ) : (
              weekOptions.map((option) => (
                <option key={option.weekStart} value={option.weekStart}>
                  {formatWeekRange(option.weekStart, option.weekEnd, lang)}
                </option>
              ))
            )}
          </select>
        </label>
      </div>

      {isError ? (
        <LoadError
          onRetry={() => {
            void queryClient.invalidateQueries({ queryKey: ["farm", farmId] })
            void queryClient.invalidateQueries({ queryKey: ["week-review", farmId] })
          }}
        />
      ) : (
        <section className={`${cardClass} p-5`}>
          <h2 className="text-[15px] font-bold text-text">{t("weekReview.perBlock")}</h2>

          <div className="mt-3 overflow-x-auto md:overflow-visible">
            <table className="w-full border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-line text-start text-[11px] font-semibold uppercase tracking-wider text-mut">
                  <th className="py-2 pe-4 text-start font-semibold">
                    {t("weekReview.colBlock")}
                  </th>
                  <th className="py-2 pe-4 text-start font-semibold">
                    {t("weekReview.colStage")}
                  </th>
                  <th className="py-2 pe-4 text-start font-semibold">
                    {t("weekReview.colWaterVsNeed")}
                  </th>
                  <th className="py-2 pe-4 text-start font-semibold">
                    {t("weekReview.colPestPressure")}
                  </th>
                  <th className="py-2 text-start font-semibold">
                    {t("weekReview.colHarvestVsForecast")}
                  </th>
                </tr>
              </thead>
              {isLoading ? (
                <tbody className="divide-y divide-line">
                  {[0, 1, 2].map((idx) => (
                    <tr key={idx}>
                      <td className="py-3 pe-4">
                        <div className="h-4 w-28 animate-pulse rounded bg-[#E5E7EB]" />
                      </td>
                      <td className="py-3 pe-4">
                        <div className="h-4 w-32 animate-pulse rounded bg-[#E5E7EB]" />
                      </td>
                      <td className="py-3 pe-4">
                        <div className="h-4 w-36 animate-pulse rounded bg-[#E5E7EB]" />
                      </td>
                      <td className="py-3 pe-4">
                        <div className="h-4 w-16 animate-pulse rounded bg-[#E5E7EB]" />
                      </td>
                      <td className="py-3">
                        <div className="h-4 w-28 animate-pulse rounded bg-[#E5E7EB]" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              ) : showRows ? (
                <tbody className="divide-y divide-line">
                  {blocks.map((row) => (
                    <tr
                      key={row.block.id}
                      onClick={() => void navigate(`/blocks/${row.block.id}/overview`)}
                      className="group cursor-pointer transition-colors hover:bg-[#F9FBF9]"
                    >
                      <td className="py-3 pe-4 font-semibold text-text">
                        <Link
                          to={`/blocks/${row.block.id}/overview`}
                          onClick={(event) => event.stopPropagation()}
                          className="group-hover:underline"
                        >
                          {row.block.name}
                        </Link>
                      </td>
                      <td className="py-3 pe-4">{renderStageCell(row)}</td>
                      <td className="py-3 pe-4">{renderWaterCell(row)}</td>
                      <td className="py-3 pe-4">
                        <span className="inline-flex items-center gap-1.5">
                          <span className="text-mut">—</span>
                          <Phase2Tag />
                        </span>
                      </td>
                      <td className="py-3">{renderHarvestCell(row)}</td>
                    </tr>
                  ))}
                </tbody>
              ) : null}
            </table>
          </div>

          {!isLoading && !showRows ? (
            <div className="flex items-center justify-center py-8 text-center">
              <p className="text-[14px] font-bold text-text">{t("weekReview.empty")}</p>
            </div>
          ) : null}
        </section>
      )}

      <section className={`${cardClass} p-5`}>
        <h2 className="text-[15px] font-bold text-text">{t("weekReview.proposedTitle")}</h2>
        <p className="mt-1 text-[13px] text-mut">{t("weekReview.proposedSub")}</p>
        <p className="mt-3 text-[13px] text-mut">{t("weekReview.noChangesProposed")}</p>
        <button
          type="button"
          disabled
          aria-disabled="true"
          title={t("weekReview.proposeChangeHint")}
          className="mt-3 inline-flex h-9 cursor-not-allowed items-center gap-2 rounded-full border border-line bg-[#F3F5F3] px-4 text-[13px] font-semibold text-mut"
        >
          <span>{t("weekReview.proposeChange")}</span>
          <Phase2Tag />
        </button>
      </section>
    </div>
  )
}
