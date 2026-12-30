import { useQuery, useQueryClient } from "@tanstack/react-query"
import { CalendarDays } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { ApiError, apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { localizedName, type BlockListItem } from "../blocks/types"
import { isoWeekText } from "../journal/display"
import type { CatalogStage, CropStages } from "../stages/types"
import { asNumber, formatMediumDate } from "../weather/format"
import { ChoiceChip, LoadError, PageSkeleton, cardClass, primaryBtn } from "../weather/ui"
import { CreateCropPlanDrawer } from "./CreateCropPlanDrawer"
import { DeviationsCard } from "./DeviationsCard"
import { EditWeekDrawer } from "./EditWeekDrawer"
import {
  normalizeDeviations,
  type CropPlanOut,
  type CropPlanWeek,
  type PlanDeviationsResponse,
} from "./types"
import { seasonText, type SeasonStart } from "../seasons/seasons"

function formatMetric(value: string | null | undefined, lang: string): string | null {
  const parsed = asNumber(value)
  if (parsed === null) return null
  const decimals = Number.isInteger(parsed) ? 0 : 1
  return formatNumber(parsed, decimals, lang)
}

function formatNpk(
  n: string | null | undefined,
  p: string | null | undefined,
  k: string | null | undefined,
  lang: string,
): string | null {
  const nText = formatMetric(n, lang)
  const pText = formatMetric(p, lang)
  const kText = formatMetric(k, lang)
  if (nText === null && pText === null && kText === null) return null
  return `${nText ?? "—"} · ${pText ?? "—"} · ${kText ?? "—"}`
}

function stageLabel(
  code: string | null | undefined,
  stageByCode: Map<string, CatalogStage>,
  lang: string,
): string | null {
  if (code === null || code === undefined || code.trim() === "") return null
  const found = stageByCode.get(code)
  if (found !== undefined) return localizedName(found.name, lang)
  return code
}

async function fetchCropPlan(blockId: string, seasonYear: number): Promise<CropPlanOut | null> {
  try {
    return await apiGet<CropPlanOut>(
      `/v1/blocks/${blockId}/crop-plan?season_year=${encodeURIComponent(String(seasonYear))}`,
    )
  } catch (error: unknown) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

async function fetchDeviations(
  blockId: string,
  seasonYear: number,
): Promise<PlanDeviationsResponse> {
  try {
    return await apiGet<PlanDeviationsResponse>(
      `/v1/blocks/${blockId}/crop-plan/deviations?season_year=${encodeURIComponent(String(seasonYear))}`,
    )
  } catch (error: unknown) {
    if (error instanceof ApiError && error.status === 404) return []
    throw error
  }
}

export function CropPlanTab({
  block,
  currentYear,
  seasonStart,
  lang,
  hideSeasons = false,
}: {
  block: Pick<BlockListItem, "id" | "name" | "crop"> | null
  currentYear: number
  seasonStart: SeasonStart
  lang: string
  /** The block Plan & season page has its own season picker (D-142). */
  hideSeasons?: boolean
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [seasonYear, setSeasonYear] = useState(currentYear)
  const [createOpen, setCreateOpen] = useState(false)
  const [editingWeek, setEditingWeek] = useState<CropPlanWeek | null>(null)

  const blockId = block?.id ?? null
  const cropId = block?.crop?.id ?? null
  const seasonOptions = [currentYear - 1, currentYear, currentYear + 1]

  const planQuery = useQuery({
    queryKey: ["crop-plan", blockId, seasonYear],
    queryFn: () => fetchCropPlan(blockId ?? "", seasonYear),
    enabled: blockId !== null,
  })

  const deviationsQuery = useQuery({
    queryKey: ["crop-plan-deviations", blockId, seasonYear],
    queryFn: () => fetchDeviations(blockId ?? "", seasonYear),
    enabled: blockId !== null,
  })

  const stagesQuery = useQuery({
    queryKey: ["catalog", "stages", cropId],
    queryFn: () => apiGet<CropStages>(`/v1/catalog/crops/${cropId}/stages`),
    enabled: cropId !== null,
  })

  const stages = useMemo(() => stagesQuery.data?.stages ?? [], [stagesQuery.data])
  const stageByCode = useMemo(
    () => new Map(stages.map((stage) => [stage.code, stage])),
    [stages],
  )
  const deviations = useMemo(
    () => normalizeDeviations(deviationsQuery.data),
    [deviationsQuery.data],
  )

  if (block === null || blockId === null) {
    return (
      <section className={cardClass}>
        <div className="flex flex-col items-center gap-2 px-6 py-16 text-center">
          <p className="text-[16px] font-bold">{t("plans.chooseBlockTitle")}</p>
          <p className="max-w-[420px] text-[13px] text-mut">{t("plans.chooseBlockSub")}</p>
        </div>
      </section>
    )
  }

  if (planQuery.isPending) return <PageSkeleton />

  if (planQuery.isError) {
    return (
      <LoadError
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ["crop-plan", blockId, seasonYear] })
          void queryClient.invalidateQueries({
            queryKey: ["crop-plan-deviations", blockId, seasonYear],
          })
        }}
      />
    )
  }

  const plan = planQuery.data
  const hasPlan = plan !== null && plan !== undefined && (plan.weeks.length > 0 || plan.version > 0)

  function refreshAll() {
    void queryClient.invalidateQueries({ queryKey: ["crop-plan", blockId, seasonYear] })
    void queryClient.invalidateQueries({
      queryKey: ["crop-plan-deviations", blockId, seasonYear],
    })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className={`flex flex-wrap items-center gap-2 ${hideSeasons ? "hidden" : ""}`}>
          {seasonOptions.map((year) => (
            <ChoiceChip
              key={year}
              selected={seasonYear === year}
              onClick={() => setSeasonYear(year)}
            >
              {seasonText(year, seasonStart)}
            </ChoiceChip>
          ))}
        </div>
        {hasPlan ? (
          <p className="text-[12px] text-mut">{t("plans.cropPlan.editHint")}</p>
        ) : null}
      </div>

      <section className={cardClass}>
        {!hasPlan ? (
          <div className="flex flex-col items-center gap-3 px-6 py-16 text-center">
            <div className="flex size-12 items-center justify-center rounded-[14px] bg-mint text-pri">
              <CalendarDays className="size-5" aria-hidden="true" />
            </div>
            <p className="text-[16px] font-bold">{t("plans.cropPlan.emptyTitle")}</p>
            <p className="max-w-[460px] text-[13px] text-mut">
              {t("plans.cropPlan.emptyText")}
            </p>
            <button
              type="button"
              className={primaryBtn}
              onClick={() => setCreateOpen(true)}
            >
              {t("plans.cropPlan.createAction")}
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-start text-[13px]">
              <thead className="text-[12px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.cropPlan.colWeek")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.cropPlan.colStage")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.cropPlan.colIrrigation")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.cropPlan.colNpk")}
                  </th>
                  <th className="py-2 pe-3 text-start font-semibold">
                    {t("plans.cropPlan.colTreatments")}
                  </th>
                  <th className="py-2 text-start font-semibold">
                    {t("plans.cropPlan.colNotes")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {plan.weeks.map((week) => {
                  const planStage = stageLabel(week.plan.stage_code, stageByCode, lang)
                  const actualStage = stageLabel(week.actual.stage_confirmed, stageByCode, lang)
                  const planIrr = formatMetric(week.plan.irrigation_mm, lang)
                  const actualIrr = formatMetric(week.actual.irrigation_mm, lang)
                  const planNpk = formatNpk(
                    week.plan.n_kg_ha,
                    week.plan.p_kg_ha,
                    week.plan.k_kg_ha,
                    lang,
                  )
                  const actualNpk = formatNpk(
                    week.actual.n_kg_ha,
                    week.actual.p_kg_ha,
                    week.actual.k_kg_ha,
                    lang,
                  )
                  const actualTreatments =
                    week.actual.treatments.length > 0
                      ? week.actual.treatments.join(", ")
                      : null

                  const cellButtonClass =
                    "block w-full rounded-lg px-1.5 py-1 text-start transition-colors hover:bg-mint/40 focus:outline-none focus:ring-2 focus:ring-mint"

                  return (
                    <tr
                      key={week.week_start}
                      className="border-b border-line last:border-b-0"
                    >
                      <td className="py-2.5 pe-3 align-top whitespace-nowrap">
                        <p className="font-semibold" dir="ltr">
                          {t("journal.isoWeek", { week: isoWeekText(week.week_start, lang) })}
                        </p>
                        <p className="text-[12px] text-mut">
                          {formatMediumDate(week.week_start, lang)}
                        </p>
                      </td>
                      <td className="py-1.5 pe-2 align-top">
                        <button
                          type="button"
                          className={cellButtonClass}
                          onClick={() => setEditingWeek(week)}
                        >
                          <span className="block font-medium text-text">
                            {planStage ?? "—"}
                          </span>
                          {actualStage !== null ? (
                            <span className="block text-[12px] text-mut">
                              {t("plans.cropPlan.actualValue", { value: actualStage })}
                            </span>
                          ) : null}
                        </button>
                      </td>
                      <td className="py-1.5 pe-2 align-top">
                        <button
                          type="button"
                          className={cellButtonClass}
                          onClick={() => setEditingWeek(week)}
                        >
                          <span className="block font-medium text-text" dir="ltr">
                            {planIrr ?? "—"}
                          </span>
                          {actualIrr !== null ? (
                            <span className="block text-[12px] text-mut">
                              {t("plans.cropPlan.actualValue", { value: actualIrr })}
                            </span>
                          ) : null}
                        </button>
                      </td>
                      <td className="py-1.5 pe-2 align-top">
                        <button
                          type="button"
                          className={cellButtonClass}
                          onClick={() => setEditingWeek(week)}
                        >
                          <span className="block font-medium text-text" dir="ltr">
                            {planNpk ?? "—"}
                          </span>
                          {actualNpk !== null ? (
                            <span className="block text-[12px] text-mut">
                              {t("plans.cropPlan.actualValue", { value: actualNpk })}
                            </span>
                          ) : null}
                        </button>
                      </td>
                      <td className="py-1.5 pe-2 align-top">
                        <button
                          type="button"
                          className={cellButtonClass}
                          onClick={() => setEditingWeek(week)}
                        >
                          <span className="block text-text">
                            {week.plan.treatments !== null && week.plan.treatments.trim() !== ""
                              ? week.plan.treatments
                              : "—"}
                          </span>
                          {actualTreatments !== null ? (
                            <span className="block text-[12px] text-mut">
                              {t("plans.cropPlan.actualValue", { value: actualTreatments })}
                            </span>
                          ) : null}
                        </button>
                      </td>
                      <td className="py-1.5 align-top">
                        <button
                          type="button"
                          className={cellButtonClass}
                          onClick={() => setEditingWeek(week)}
                        >
                          <span className="block text-mut">
                            {week.plan.notes !== null && week.plan.notes.trim() !== ""
                              ? week.plan.notes
                              : "—"}
                          </span>
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <DeviationsCard
        deviations={deviations}
        loading={deviationsQuery.isPending}
        error={deviationsQuery.isError}
        onRetry={() =>
          void queryClient.invalidateQueries({
            queryKey: ["crop-plan-deviations", blockId, seasonYear],
          })
        }
        lang={lang}
      />

      <CreateCropPlanDrawer
        open={createOpen}
        onOpenChange={setCreateOpen}
        blockId={blockId}
        blockName={block.name}
        seasonYear={seasonYear}
        seasonStart={seasonStart}
        onCreated={refreshAll}
      />

      <EditWeekDrawer
        open={editingWeek !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setEditingWeek(null)
        }}
        blockId={blockId}
        blockName={block.name}
        version={plan?.version ?? 1}
        week={editingWeek}
        stages={stages}
        lang={lang}
        onSaved={refreshAll}
        onConflict={refreshAll}
      />
    </div>
  )
}
