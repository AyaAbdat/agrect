import { useQuery } from "@tanstack/react-query"
import { useMemo, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { addDays, sundayOf } from "../../lib/weeks"
import { showDecimal, varietyName } from "../blocks/display"
import { activeLang, cropLabel, localizedName, type BlockDetail, type CatalogVariety } from "../blocks/types"
import type { OperationType } from "../journal/types"
import { CropPlanTab } from "../plans/CropPlanTab"
import type { CropPlanOut } from "../plans/types"
import { SeasonPicker } from "../seasons/SeasonPicker"
import { seasonBounds, seasonOf, seasonText, startForCrop, useSeasonStarts } from "../seasons/seasons"
import type { FarmClock } from "../soilwater/types"
import { readBlockStages } from "../stages/load"
import type { TimelineResponse } from "../timeline/model"
import { farmToday, formatMediumDate } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass } from "../weather/ui"

const FERTILISER: OperationType[] = ["fertigation", "foliar_application", "nitrogen_application"]
const PROTECTION: OperationType[] = ["crop_protection_spray", "herbicide", "growth_regulator"]

type RowKey = "stages" | "irrigation" | "fertiliser" | "protection" | "harvest"
const ROWS: RowKey[] = ["stages", "irrigation", "fertiliser", "protection", "harvest"]
const ROW_COLOR: Record<RowKey, string> = {
  stages: "#7C3AED",
  irrigation: "#2563EB",
  fertiliser: "#16A34A",
  protection: "#D97706",
  harvest: "#B45309",
}

type Cell = { planned: boolean; done: boolean; tip: string[] }

/** Weeks (Sundays) of a season; a week belongs to the season of its Wednesday (D-142). */
function seasonWeeks(from: string, to: string): string[] {
  const weeks: string[] = []
  let week = sundayOf(from)
  if (addDays(week, 3) < from) week = addDays(week, 7)
  while (addDays(week, 3) <= to) {
    weeks.push(week)
    week = addDays(week, 7)
  }
  return weeks
}

async function fetchPlan(blockId: string, season: number): Promise<CropPlanOut | null> {
  try {
    return await apiGet<CropPlanOut>(`/v1/blocks/${blockId}/crop-plan?season_year=${season}`)
  } catch (error: unknown) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

const num = (value: string | null | undefined): number => (value == null ? 0 : Number(value))

/**
 * Plan & season (build 2, D-142): one block's season timeline (growth stages, irrigation,
 * fertiliser, protection and harvest, done against planned, a line for today and what's next)
 * and its crop plan with deviations. Seasons follow the block's crop (build 1).
 */
export function PlanSeasonPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId } = useParams()
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId
  const [picked, setPicked] = useState<number | null>(null)
  // The grid is wider than a phone; it opens once on this week rather than on the season's first month.
  const scrolledFor = useRef<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined,
  })
  const startsQuery = useSeasonStarts(farmId)
  const cropId = blockQuery.data?.crop?.id ?? null
  const varietiesQuery = useQuery({
    queryKey: ["catalog", "varieties", cropId],
    queryFn: () => apiGet<CatalogVariety[]>(`/v1/catalog/crops/${cropId}/varieties`),
    enabled: cropId !== null,
  })
  const today = farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)
  const start = startForCrop(startsQuery.data, cropId)
  const ready = today !== null && startsQuery.data !== undefined && blockQuery.data !== undefined
  const current = ready ? seasonOf(today, start) : null
  const season = picked ?? current
  const bounds = season === null ? null : seasonBounds(season, start)

  const timelineQuery = useQuery({
    queryKey: ["timeline", farmId, bounds?.from, bounds?.to, blockId],
    queryFn: () =>
      apiGet<TimelineResponse>(
        `/v1/farms/${farmId}/timeline?from=${bounds?.from}&to=${bounds?.to}&block_id=${blockId}`,
      ),
    enabled: farmId !== null && bounds !== null && blockId !== undefined,
  })
  const planQuery = useQuery({
    queryKey: ["crop-plan", blockId, season],
    queryFn: () => fetchPlan(blockId ?? "", season ?? 0),
    enabled: blockId !== undefined && season !== null,
  })
  const stagesQuery = useQuery({
    queryKey: ["block-stages", blockId, season],
    queryFn: () => readBlockStages(blockId ?? "", season ?? 0),
    enabled: blockId !== undefined && season !== null && cropId !== null,
  })

  const weeks = useMemo(() => (bounds === null ? [] : seasonWeeks(bounds.from, bounds.to)), [bounds])
  const grid = useMemo(() => {
    const cells: Record<RowKey, Map<string, Cell>> = {
      stages: new Map(),
      irrigation: new Map(),
      fertiliser: new Map(),
      protection: new Map(),
      harvest: new Map(),
    }
    const mark = (row: RowKey, week: string, kind: "planned" | "done", tip: string) => {
      const cell = cells[row].get(week) ?? { planned: false, done: false, tip: [] }
      cell[kind] = true
      if (tip !== "" && !cell.tip.includes(tip)) cell.tip.push(tip)
      cells[row].set(week, cell)
    }
    const planned = t("planSeason.planned")
    const done = t("planSeason.done")
    for (const week of planQuery.data?.weeks ?? []) {
      const plan = week.plan
      if (plan.stage_code) mark("stages", week.week_start, "planned", `${planned}: ${plan.stage_code}`)
      if (num(plan.irrigation_mm) > 0)
        mark("irrigation", week.week_start, "planned", `${planned}: ${formatNumber(num(plan.irrigation_mm), 0, lang)} mm`)
      if (num(plan.n_kg_ha) + num(plan.p_kg_ha) + num(plan.k_kg_ha) > 0)
        mark("fertiliser", week.week_start, "planned", planned)
      if (plan.treatments) mark("protection", week.week_start, "planned", `${planned}: ${plan.treatments}`)
      if (week.actual.stage_confirmed) mark("stages", week.week_start, "done", `${done}: ${week.actual.stage_confirmed}`)
    }
    const row = timelineQuery.data?.blocks[0]
    for (const stage of row?.stages ?? []) {
      mark("stages", sundayOf(stage.date), "done", `${done}: ${localizedName(stage.names, lang)}`)
    }
    for (const bin of row?.irrigation_weeks ?? []) {
      if (bin.count > 0) mark("irrigation", sundayOf(bin.week_start), "done", t("planSeason.irrigations", { count: bin.count }))
    }
    for (const op of row?.operations ?? []) {
      const key: RowKey | null = FERTILISER.includes(op.type) ? "fertiliser" : PROTECTION.includes(op.type) ? "protection" : null
      if (key !== null) mark(key, sundayOf(op.date), "done", op.products.join(", "))
    }
    for (const entry of row?.harvest ?? []) {
      mark("harvest", sundayOf(entry.date), "done", `${formatNumber(Number(entry.kg), 0, lang)} kg`)
    }
    return cells
  }, [planQuery.data, timelineQuery.data, lang, t])

  if (blockId === undefined || farmId === null) return null
  if (farmQuery.isError || blockQuery.isError || startsQuery.isError) {
    return <LoadError onRetry={() => void blockQuery.refetch()} />
  }
  if (!ready || season === null || current === null || bounds === null) return <PageSkeleton />
  const block = blockQuery.data
  const thisWeek = sundayOf(today)
  const todayIndex = weeks.indexOf(thisWeek)

  // What's next: the next planned weeks (from this week on) and the next predicted stage.
  const upcoming = (planQuery.data?.weeks ?? [])
    .filter((week) => week.week_start >= thisWeek)
    .map((week) => {
      const parts: string[] = []
      if (week.plan.stage_code) parts.push(t("planSeason.next.stage", { stage: week.plan.stage_code }))
      if (num(week.plan.irrigation_mm) > 0)
        parts.push(t("planSeason.next.irrigation", { mm: formatNumber(num(week.plan.irrigation_mm), 0, lang) }))
      if (num(week.plan.n_kg_ha) + num(week.plan.p_kg_ha) + num(week.plan.k_kg_ha) > 0)
        parts.push(
          t("planSeason.next.fertiliser", {
            npk: [week.plan.n_kg_ha, week.plan.p_kg_ha, week.plan.k_kg_ha]
              .map((v) => formatNumber(num(v), 0, lang))
              .join(" · "),
          }),
        )
      if (week.plan.treatments) parts.push(t("planSeason.next.treatment", { what: week.plan.treatments }))
      return { week: week.week_start, parts }
    })
    .filter((item) => item.parts.length > 0)
    .slice(0, 4)
  const nextStage = stagesQuery.data?.stages.find((row) => row.date !== null && row.date >= today && row.label !== "observed")

  // A week belongs to the month of its Wednesday, the same rule that puts it in a season.
  const wednesday = (iso: string) => new Date(Date.parse(`${iso}T12:00:00Z`) + 3 * 86_400_000)
  const monthStarts = weeks
    .map((week, index) => ({ week, index }))
    .filter(({ week, index }) => index === 0 || wednesday(week).getUTCMonth() !== wednesday(weeks[index - 1]).getUTCMonth())
  const monthName = (iso: string) =>
    new Intl.DateTimeFormat(`${lang}-u-nu-latn`, { month: "short", timeZone: "UTC" }).format(wednesday(iso))

  const details = t("blocks.setupSub", {
    crop: cropLabel(block.crop, lang) ?? t("common.missing"),
    variety: varietyName(block.plantings[0], varietiesQuery.data ?? []) ?? t("common.missing"),
    area: showDecimal(block.net_area_ha, 2, lang, t("common.missing")),
  })

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={block.name}
        title={t("nav.planSeason")}
        sub={t("planSeason.sub")}
        details={details}
        actions={<SeasonPicker value={season} current={current} start={start} onChange={setPicked} />}
      />

      <section className={cardClass} data-testid="block-timeline">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-bold">{t("planSeason.timelineTitle")}</h2>
            <p className="text-[12px] text-mut" dir="auto">
              {t("planSeason.timelineSub", {
                season: seasonText(season, start),
                from: formatMediumDate(bounds.from, lang),
                to: formatMediumDate(bounds.to, lang),
              })}
            </p>
          </div>
          <ul className="flex flex-wrap items-center gap-3 text-[12px] text-mut">
            <li className="flex items-center gap-1.5">
              <span className="inline-block h-3 w-4 rounded-sm bg-[#475569]" /> {t("planSeason.done")}
            </li>
            <li className="flex items-center gap-1.5">
              <span className="inline-block h-3 w-4 rounded-sm border border-dashed border-[#475569] bg-white" />{" "}
              {t("planSeason.planned")}
            </li>
            <li className="flex items-center gap-1.5">
              <span className="inline-block h-3 w-0.5 bg-red" /> {t("planSeason.today")}
            </li>
          </ul>
        </div>
        {timelineQuery.isLoading || planQuery.isLoading ? <div className="mt-3 h-40 animate-pulse rounded-xl bg-[#EEF1EE]" /> : null}
        <div
          className="mt-3 overflow-x-auto"
          dir="ltr"
          ref={(el) => {
            const key = `${blockId}:${season}`
            if (el === null || todayIndex < 0 || scrolledFor.current === key || el.scrollWidth <= el.clientWidth) return
            scrolledFor.current = key
            const label = 140
            const column = (el.scrollWidth - label) / weeks.length
            el.scrollLeft = Math.max(0, label + column * todayIndex - el.clientWidth / 2)
          }}
        >
          <div className="relative min-w-[860px]">
            <div className="grid" style={{ gridTemplateColumns: `140px repeat(${weeks.length}, minmax(0, 1fr))` }}>
              <div className="sticky left-0 z-10 bg-white" />
              {weeks.map((week, index) => {
                const label = monthStarts.find((m) => m.index === index)
                return (
                  <div key={week} className="h-6 border-s border-line/60 ps-0.5 text-[10px] font-semibold text-mut">
                    {label !== undefined ? monthName(week) : ""}
                  </div>
                )
              })}
              {ROWS.map((row) => (
                <div key={row} className="contents">
                  <div className="sticky left-0 z-10 flex h-9 items-center bg-white pe-2 text-[12px] font-semibold" dir={lang === "ar" ? "rtl" : "ltr"}>
                    <span className="me-1.5 inline-block size-2.5 rounded-full" style={{ backgroundColor: ROW_COLOR[row] }} />
                    {t(`planSeason.rows.${row}`)}
                  </div>
                  {weeks.map((week) => {
                    const cell = grid[row].get(week)
                    const color = ROW_COLOR[row]
                    return (
                      <div key={week} className="flex h-9 items-center border-s border-line/40 px-[1px]">
                        {cell !== undefined ? (
                          <span
                            title={cell.tip.join(" · ")}
                            data-cell={`${row}-${cell.done ? "done" : "planned"}`}
                            className="block h-4 w-full rounded-[3px]"
                            style={
                              cell.done
                                ? { backgroundColor: color, outline: cell.planned ? `1px solid ${color}` : undefined }
                                : { border: `1px dashed ${color}`, backgroundColor: `${color}1A` }
                            }
                          />
                        ) : null}
                      </div>
                    )
                  })}
                </div>
              ))}
            </div>
            {todayIndex >= 0 ? (
              <div
                aria-label={t("planSeason.today")}
                className="pointer-events-none absolute bottom-0 top-0 w-0.5 bg-red"
                style={{
                  left: `calc(140px + (100% - 140px) * ${(todayIndex + (new Date(`${today}T12:00:00Z`).getUTCDay() + 0.5) / 7) / weeks.length})`,
                }}
              />
            ) : null}
          </div>
        </div>
        <div className="mt-4 border-t border-line pt-3">
          <h3 className="text-[14px] font-bold">{t("planSeason.nextTitle")}</h3>
          <ul className="mt-2 flex flex-col gap-1.5 text-[13px]" data-testid="whats-next">
            {nextStage !== undefined && nextStage.date !== null ? (
              <li>
                <span className="font-semibold">{formatMediumDate(nextStage.date, lang)}</span>
                {" · "}
                {t("planSeason.next.predictedStage", { stage: localizedName(nextStage.stage.name, lang) })}
              </li>
            ) : null}
            {upcoming.map((item) => (
              <li key={item.week}>
                <span className="font-semibold">{t("planSeason.weekOf", { date: formatMediumDate(item.week, lang) })}</span>
                {" · "}
                {item.parts.join(" · ")}
              </li>
            ))}
            {upcoming.length === 0 && (nextStage === undefined || nextStage.date === null) ? (
              <li className="text-mut">{planQuery.data ? t("planSeason.nothingNext") : t("planSeason.noPlanNext")}</li>
            ) : null}
          </ul>
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-[15px] font-bold">{t("planSeason.planTitle")}</h2>
        <CropPlanTab
          key={`${block.id}-${season}`}
          block={block}
          currentYear={season}
          seasonStart={start}
          lang={lang}
          hideSeasons
        />
      </section>
    </div>
  )
}
