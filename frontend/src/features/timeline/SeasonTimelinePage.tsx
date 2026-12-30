import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { activeLang } from "../blocks/types"
import type { FarmClock } from "../soilwater/types"
import { farmToday } from "../weather/format"
import {
  ChoiceChip,
  LoadError,
  PageHeader,
  PageSkeleton,
  primaryBtn,
} from "../weather/ui"
import {
  mapTimelineRow,
  monthLabels,
  seasonAxisBounds,
  type TimelineResponse,
  type TimelineRowData,
  type TimelineSpan,
} from "./model"
import { TimelineGrid } from "./TimelineGrid"
import { SeasonPicker } from "../seasons/SeasonPicker"
import { DEFAULT_START, seasonOf, seasonText } from "../seasons/seasons"

export function SeasonTimelinePage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const queryClient = useQueryClient()
  const farmId = currentFarmId
  const [span, setSpan] = useState<TimelineSpan>("this")

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })

  const todayIso = farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)
  // Farm timeline: seasons run September to August, named by the year they end (D-142).
  const currentYear = todayIso === null ? null : seasonOf(todayIso)
  const [picked, setPicked] = useState<number | null>(null)
  const chosen = picked ?? currentYear
  const years = useMemo(() => {
    if (chosen === null) return []
    return span === "this" ? [chosen] : [chosen - 1, chosen]
  }, [chosen, span])

  const fromDate = years.length > 0 ? seasonAxisBounds(years[0]).from : ""
  const toDate = years.length > 0 ? seasonAxisBounds(years[years.length - 1]).to : ""

  const timelineQuery = useQuery({
    queryKey: ["timeline", farmId, fromDate, toDate],
    queryFn: () =>
      apiGet<TimelineResponse>(`/v1/farms/${farmId}/timeline?from=${fromDate}&to=${toDate}`),
    enabled: farmId !== null && fromDate !== "" && toDate !== "",
  })

  const rows: TimelineRowData[] = useMemo(() => {
    const blocks = timelineQuery.data?.blocks ?? []
    return [...blocks]
      .sort((left, right) => left.block.name.localeCompare(right.block.name, lang))
      .map((row) => mapTimelineRow(row, years))
  }, [timelineQuery.data, years, lang])

  if (farmId === null) return null
  if (farmQuery.isError || timelineQuery.isError) {
    return (
      <LoadError
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ["farm", farmId] })
          void queryClient.invalidateQueries({ queryKey: ["timeline", farmId] })
        }}
      />
    )
  }
  if (
    farmQuery.isPending ||
    timelineQuery.isPending ||
    todayIso === null ||
    currentYear === null ||
    timelineQuery.data === undefined
  ) {
    return <PageSkeleton />
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("nav.farm")}
        title={t("nav.seasonTimeline")}
        sub={t("timeline.sub")}
        actions={
          <button
            type="button"
            disabled
            aria-disabled="true"
            title={t("timeline.addCropHint")}
            className="inline-flex h-9 cursor-not-allowed items-center gap-2 rounded-full border border-line bg-[#F3F5F3] px-3.5 text-[13px] font-semibold text-mut"
          >
            <Plus className="size-4" aria-hidden="true" />
            <span>{t("timeline.addCrop")}</span>
            <span className="rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[12px] font-semibold text-mut">
              {t("timeline.phase2")}
            </span>
          </button>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <ChoiceChip selected={span === "this"} onClick={() => setSpan("this")}>
          {t("timeline.thisSeason")}
        </ChoiceChip>
        <ChoiceChip selected={span === "two"} onClick={() => setSpan("two")}>
          {t("timeline.twoSeasons")}
        </ChoiceChip>
        {chosen !== null && currentYear !== null ? (
          <SeasonPicker
            value={chosen}
            current={currentYear}
            start={DEFAULT_START}
            onChange={setPicked}
          />
        ) : null}
      </div>

      {rows.length === 0 ? (
        <section className="overflow-hidden rounded-2xl border border-line bg-white">
          <div className="overflow-x-auto" dir="ltr">
            <div className="flex min-w-[760px] items-center border-b border-line bg-white px-5 py-3">
              <div
                className="w-[180px] shrink-0 text-[12px] font-semibold uppercase tracking-wider text-mut"
                dir={lang === "ar" ? "rtl" : "ltr"}
              >
                {t("timeline.colBlock")}
              </div>
              <div className="grid flex-1 grid-cols-12">
                {monthLabels(lang).map((label, idx) => (
                  <span key={idx} className="text-center text-[12px] font-medium text-mut">
                    {label}
                  </span>
                ))}
              </div>
            </div>
          </div>
          <div className="flex flex-col items-center justify-center gap-3 px-6 py-20 text-center">
            <div className="flex size-11 items-center justify-center rounded-xl bg-mint text-pri">
              <Plus className="size-5" aria-hidden="true" />
            </div>
            <p className="text-[15px] font-bold text-text">{t("timeline.emptyTitle")}</p>
            <p className="max-w-[340px] text-[13px] leading-relaxed text-mut">
              {t("timeline.emptyText")}
            </p>
            <Link to="/blocks/new" className={`mt-1 inline-flex items-center gap-1.5 ${primaryBtn}`}>
              <Plus className="size-4" aria-hidden="true" />
              <span>{t("timeline.addCrop")}</span>
            </Link>
          </div>
        </section>
      ) : (
        <TimelineGrid
          rows={rows}
          years={years}
          todayIso={todayIso}
          lang={lang}
          seasonLabel={(year) => seasonText(year)}
        />
      )}
    </div>
  )
}
