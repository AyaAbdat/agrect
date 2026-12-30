import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet } from "../../lib/api"
import { canSee } from "../../lib/access"
import { crumbClass } from "../../lib/navStyles"
import { UNIT_HA, UNIT_HOURS, UNIT_L, UNIT_L_H, UNIT_MM } from "../../lib/units"
import { cn } from "../../lib/utils"
import type { BlockDetail } from "../blocks/types"
import { activeLang } from "../blocks/types"
import { FixedCostNotes, MissingPricesPanel, PartialTag, UnitMismatchesPanel } from "../costs/panels"
import { shownMoney } from "../inventories/money"
import { formatMediumDate } from "../weather/format"
import { COST_SOURCES, usePivotCosts, type Period, type PivotCosts } from "./costs"
import { PeriodPicker } from "./PeriodPicker"
import { Tag, cardClass, outlineButton, primaryButton, useNumber } from "./ui"
import { ExportButton } from "../exports/ExportButton"
import { startForCrop, useSeasonStarts } from "../seasons/seasons"

function Tile({
  label,
  value,
  unit,
  known,
  unpriced = 0,
}: {
  label: string
  value: string
  unit: string | null
  known: boolean
  unpriced?: number
}) {
  const { t } = useTranslation()
  return (
    <section className={cn(cardClass, "min-w-0")}>
      <p className="text-[12px] text-mut">{label}</p>
      <p className="mt-1 text-[20px] leading-tight font-bold break-words lg:text-[22px]">
        {known ? (
          <>
            <bdi>{value}</bdi>{" "}
            {unit !== null ? <span className="text-[13px] font-semibold text-mut">{unit}</span> : null}
          </>
        ) : (
          t("common.missing")
        )}
      </p>
      <p className="mt-2 flex flex-wrap gap-1">
        <Tag kind={known ? "calculated" : "not_enough_data"} />
        {known ? <PartialTag items={unpriced} /> : null}
      </p>
    </section>
  )
}

/** One bar split by source, with the amounts in the list below it (the bar's legend and table). */
function Breakdown({ costs }: { costs: PivotCosts }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const rows = COST_SOURCES.filter((source) => source.id in costs.totals_dzd).map((source) => ({
    ...source,
    label: t(`pivotCosts.sources.${source.id}`),
    dzd: costs.totals_dzd[source.id],
    text: `${shownMoney(costs, costs.totals_dzd[source.id], lang, t)}`,
  }))
  // A bar of the visible part only would misstate the shares.
  const complete = rows.every((row) => row.dzd !== null)
  return (
    <section className={cardClass}>
      <h2 className="text-[15px] font-bold">{t("pivotCosts.breakdown")}</h2>
      {rows.length === 0 ? <p className="mt-2 text-[13px] text-mut">{t("pivotCosts.empty")}</p> : null}
      {rows.length > 0 && complete ? (
        <div
          role="img"
          aria-label={rows.map((row) => `${row.label}: ${row.text} ${t("common.dzd")}`).join(", ")}
          className="mt-3 flex h-3 w-full gap-0.5 overflow-hidden rounded-full"
        >
          {rows.map((row) => (
            <span
              key={row.id}
              title={`${row.label}: ${row.text} ${t("common.dzd")}`}
              className="h-full min-w-0 basis-0"
              style={{ flexGrow: Number(row.dzd), backgroundColor: row.color }}
            />
          ))}
        </div>
      ) : null}
      {rows.length > 0 && !complete ? (
        <p className="mt-2 text-[12px] text-mut">{t("pivotCosts.barHidden")}</p>
      ) : null}
      {rows.length > 0 ? (
        <ul className="mt-3 flex flex-col text-[13px]">
          {rows.map((row) => (
            <li
              key={row.id}
              className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-b-0"
            >
              <span className="flex min-w-0 items-center gap-2">
                <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: row.color }} aria-hidden="true" />
                {row.label}
                {row.id === "genset" && costs.genset_estimated ? <Tag kind="estimated" /> : null}
              </span>
              <span className="shrink-0 tabular-nums">
                <bdi>{row.text}</bdi> {row.dzd !== null ? t("common.dzd") : null}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

function Facts({ costs }: { costs: PivotCosts }) {
  const { t } = useTranslation()
  const num = useNumber()
  const facts = [
    { key: "water", value: costs.mm_applied, places: 1, unit: UNIT_MM },
    { key: "hours", value: costs.run_hours, places: 1, unit: UNIT_HOURS },
    { key: "diesel", value: costs.diesel_l, places: 1, unit: UNIT_L },
    { key: "area", value: costs.net_area_ha, places: 2, unit: UNIT_HA },
  ]
  return (
    <section className={cardClass}>
      <h2 className="text-[15px] font-bold">{t("pivotCosts.basis")}</h2>
      <dl className="mt-2 text-[13px]">
        {facts.map((fact) => (
          <div key={fact.key} className="flex justify-between gap-3 border-b border-line py-2 last:border-b-0">
            <dt className="text-mut">{t(`pivotCosts.facts.${fact.key}`)}</dt>
            <dd className="font-semibold">
              {fact.value === null ? (
                t("pivots.notEnoughData")
              ) : (
                <bdi dir="ltr">
                  {num(fact.value, fact.places)} {fact.unit}
                </bdi>
              )}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-[12px] text-mut">{t("pivotCosts.perMmNote")}</p>
      {costs.genset_shared && costs.genset_counted ? (
        <p className="mt-1 text-[12px] text-mut">{t("pivotCosts.sharedNote")}</p>
      ) : null}
      {costs.genset_estimated ? (
        <p className="mt-1 text-[12px] text-amb">{t("costs.gensetEstimated")}</p>
      ) : null}
      {!costs.genset_counted ? (
        <p className="mt-1 text-[12px] text-amb">{t("costs.gensetNotSplit")}</p>
      ) : null}
    </section>
  )
}

function CostsBody({ blockId, period }: { blockId: string; period: Period | null }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const query = usePivotCosts(blockId, period)
  if (period === null) {
    return <p className={cn(cardClass, "text-[13px] text-mut")}>{t("pivotCosts.chooseDates")}</p>
  }
  if (query.isPending) return <div className="h-60 animate-pulse rounded-2xl bg-[#E5E7EB]" />
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.code === "pivot.not_set") {
      return (
        <section className={cardClass}>
          <h2 className="text-[15px] font-bold">{t("pivots.overview.emptyTitle")}</h2>
          <p className="mt-1 text-[13px] text-mut">{t("pivotCosts.needsSettings")}</p>
        </section>
      )
    }
    return (
      <section className={cn(cardClass, "text-center")}>
        <p className="text-[13px]">{t("common.loadError")}</p>
        <button type="button" className={cn(primaryButton, "mt-3")} onClick={() => void query.refetch()}>
          {t("common.retry")}
        </button>
      </section>
    )
  }
  const costs = query.data
  const hidden = costs.money_hidden === true
  const dzd = t("common.dzd")
  const amount = (value: string | null, digits: 0 | 2 = 0) => shownMoney(costs, value, lang, t, digits)
  return (
    <>
      <p className="text-[13px] text-mut">
        <bdi>{formatMediumDate(costs.period_from, lang)}</bdi> – <bdi>{formatMediumDate(costs.period_to, lang)}</bdi>
      </p>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile
          label={t("pivotCosts.total")}
          value={amount(costs.total_dzd)}
          unit={hidden ? null : dzd}
          known={costs.total_dzd !== null || hidden}
          unpriced={costs.unpriced_count}
        />
        <Tile
          label={t("pivotCosts.perHa")}
          value={amount(costs.per_ha_dzd)}
          unit={hidden ? null : `${dzd}/${UNIT_HA}`}
          known={costs.per_ha_dzd !== null || (hidden && costs.net_area_ha !== null)}
          unpriced={costs.unpriced_count}
        />
        <Tile
          label={t("pivotCosts.perMm")}
          value={amount(costs.per_mm_dzd, 2)}
          unit={hidden ? null : `${dzd}/${UNIT_MM}`}
          known={costs.per_mm_dzd !== null || (hidden && costs.mm_applied !== null && costs.genset_counted)}
          unpriced={costs.per_mm_unpriced_count}
        />
        <Tile
          label={t("pivotCosts.dieselPerHour")}
          value={num(costs.diesel_l_h, 2)}
          unit={UNIT_L_H}
          known={costs.diesel_l_h !== null}
        />
      </div>
      <FixedCostNotes labourCounted={costs.labour_counted} equipmentCounted={costs.equipment_counted} />
      <MissingPricesPanel names={costs.missing_prices} />
      <UnitMismatchesPanel rows={costs.unit_mismatches} />
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <Breakdown costs={costs} />
        <Facts costs={costs} />
      </div>
    </>
  )
}

/** Pivot costs (D-132): what one pivot cost in a season or between two dates. */
export function PivotCostsPage() {
  const { t } = useTranslation()
  const { blockId } = useParams()
  const { access } = useAuth()
  const sees = canSee(access, "pivots_gensets")
  const { currentFarmId } = useAuth()
  const startsQuery = useSeasonStarts(currentFarmId)
  // undefined = this crop's current season, until the person picks another period.
  const [picked, setPeriod] = useState<Period | null | undefined>(undefined)
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined && sees,
  })
  if (blockId === undefined) return null
  const start = startForCrop(startsQuery.data, blockQuery.data?.crop?.id)
  const current =
    startsQuery.data?.crops.find((crop) => crop.crop_id === blockQuery.data?.crop?.id)?.current ??
    startsQuery.data?.default_current ??
    null
  const period: Period | null = picked !== undefined ? picked : current === null ? null : { season: current }
  return (
    <div className="flex flex-col gap-4 lg:gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={crumbClass}>
            {blockQuery.data !== undefined ? t("pivots.overview.crumb", { name: blockQuery.data.name }) : t("nav.blocks")}
          </p>
          <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{t("nav.pivotCosts")}</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          {sees ? (
            <Link to="/pivots/compare" className={cn(outlineButton, "hidden lg:inline-flex")}>
              {t("pivotCosts.compare")}
            </Link>
          ) : null}
          <ExportButton template="pivot_costs" blockId={blockId} />
        </div>
      </header>
      {sees ? (
        <>
          {current !== null ? (
            <PeriodPicker key={`${blockId}-${current}`} onChange={setPeriod} current={current} start={start} />
          ) : null}
          <CostsBody key={blockId} blockId={blockId} period={period} />
        </>
      ) : (
        <p className={`${cardClass} text-[13px]`}>{t("pivots.overview.noPart")}</p>
      )}
    </div>
  )
}
