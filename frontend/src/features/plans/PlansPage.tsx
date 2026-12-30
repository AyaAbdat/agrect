import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useMemo } from "react"
import { useTranslation } from "react-i18next"
import { useSearchParams } from "react-router"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useAuth } from "../../app/auth"
import { EmptyState } from "../../components/EmptyState"
import { apiGet } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import type { FarmClock } from "../soilwater/types"
import { farmToday } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass } from "../weather/ui"
import { seasonOf, startForCrop, useSeasonStarts } from "../seasons/seasons"
import { CropPlanTab } from "./CropPlanTab"
import { IpmTab } from "./IpmTab"
import { MaintenanceTab } from "./MaintenanceTab"
import { ProtocolsTab } from "./ProtocolsTab"
import { SeasonReviewTab } from "./SeasonReviewTab"
import type { PlansTab } from "./types"

const VALID_TABS = new Set<PlansTab>([
  "crop-plan",
  "ipm",
  "maintenance",
  "protocols",
  "season-review",
])

function readTab(raw: string | null): PlansTab {
  if (raw !== null && VALID_TABS.has(raw as PlansTab)) {
    return raw as PlansTab
  }
  return "crop-plan"
}

export function PlansPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const farmId = currentFarmId
  const tab = readTab(searchParams.get("tab"))

  const startsQuery = useSeasonStarts(farmId)
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== null,
  })

  const blocks = useMemo(
    () => (blocksQuery.data ?? []).filter((row) => row.status !== "archived"),
    [blocksQuery.data],
  )
  const blockParam = searchParams.get("block_id")
  const selectedBlock = useMemo(() => {
    if (blockParam !== null) {
      const matched = blocks.find((row) => row.id === blockParam)
      if (matched !== undefined) return matched
    }
    return blocks[0] ?? null
  }, [blockParam, blocks])

  const tabs: { id: PlansTab; label: string }[] = [
    { id: "crop-plan", label: t("plans.tabs.cropPlan") },
    { id: "ipm", label: t("plans.tabs.ipm") },
    { id: "maintenance", label: t("plans.tabs.maintenance") },
    { id: "protocols", label: t("plans.tabs.protocols") },
    { id: "season-review", label: t("plans.tabs.seasonReview") },
  ]

  function updateParams(nextTab: PlansTab, nextBlockId: string | null) {
    const next = new URLSearchParams()
    if (nextTab !== "crop-plan") next.set("tab", nextTab)
    if (nextBlockId !== null) next.set("block_id", nextBlockId)
    setSearchParams(next, { replace: true })
  }

  if (farmId === null) return null
  if (farmQuery.isPending || blocksQuery.isPending) return <PageSkeleton />
  if (farmQuery.isError || blocksQuery.isError || farmQuery.data === undefined) {
    return (
      <LoadError
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ["farm", farmId] })
          void queryClient.invalidateQueries({ queryKey: ["blocks", farmId] })
        }}
      />
    )
  }

  const today = farmToday(farmQuery.data.timezone)
  // The season today falls in for the chosen block's crop (D-142).
  const seasonStart = startForCrop(startsQuery.data, selectedBlock?.crop?.id)
  const currentYear = seasonOf(today, seasonStart)

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("plans.crumb")}
        title={t("plans.title")}
        actions={
          blocks.length === 0 ? (
            <Select disabled value={null}>
              <SelectTrigger className="h-9 min-w-[180px] rounded-full border-line bg-[#F9FAFB] px-3.5 text-[12px] font-semibold text-mut disabled:cursor-not-allowed disabled:opacity-100">
                <SelectValue placeholder={t("plans.chooseBlock")} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">{t("nav.noBlocks")}</SelectItem>
              </SelectContent>
            </Select>
          ) : (
            <Select
              value={selectedBlock?.id ?? null}
              items={Object.fromEntries(blocks.map((block) => [block.id, block.name]))}
              onValueChange={(value) => {
                if (value !== null) updateParams(tab, value)
              }}
            >
              <SelectTrigger className="h-9 min-w-[180px] rounded-full border-line bg-mint px-3.5 text-[12px] font-semibold text-pri">
                <SelectValue placeholder={t("plans.chooseBlock")} />
              </SelectTrigger>
              <SelectContent>
                {blocks.map((block) => (
                  <SelectItem key={block.id} value={block.id}>
                    {block.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )
        }
      />

      <div className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => updateParams(item.id, selectedBlock?.id ?? null)}
            className={`-mb-px border-b-2 px-3 py-2 text-[13px] font-semibold ${
              tab === item.id ? "border-pri text-pri" : "border-transparent text-mut"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "crop-plan" ? (
        <CropPlanTab
          key={`${selectedBlock?.id}-${currentYear}`}
          block={selectedBlock}
          currentYear={currentYear}
          seasonStart={seasonStart}
          lang={lang}
        />
      ) : tab === "ipm" ? (
        <IpmTab farmId={farmId} block={selectedBlock} today={today} lang={lang} />
      ) : tab === "maintenance" ? (
        <MaintenanceTab
          farmId={farmId}
          block={selectedBlock}
          today={today}
          lang={lang}
        />
      ) : tab === "protocols" ? (
        <ProtocolsTab farmId={farmId} block={selectedBlock} lang={lang} />
      ) : tab === "season-review" ? (
        <SeasonReviewTab
          key={`${selectedBlock?.id}-${currentYear}`}
          block={selectedBlock}
          currentYear={currentYear}
          seasonStart={seasonStart}
          lang={lang}
        />
      ) : (
        <section className={cardClass}>
          <EmptyState phase="phase2" />
        </section>
      )}
    </div>
  )
}
