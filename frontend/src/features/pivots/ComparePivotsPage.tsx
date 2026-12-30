import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { canSee } from "../../lib/access"
import { crumbClass } from "../../lib/navStyles"
import { UNIT_HA, UNIT_L_H, UNIT_MM } from "../../lib/units"
import { cn } from "../../lib/utils"
import { activeLang } from "../blocks/types"
import { FixedCostNotes, MissingPricesPanel, PartialTag } from "../costs/panels"
import { shownMoney } from "../inventories/money"
import { COST_SOURCES, usePivotCompare, type Period, type PivotCompare, type PivotCompareRow } from "./costs"
import { PeriodPicker } from "./PeriodPicker"
import { Tag, cardClass, primaryButton, useNumber } from "./ui"
import { ExportButton } from "../exports/ExportButton"
import { DEFAULT_START, useSeasonStarts } from "../seasons/seasons"

const head = "min-w-16 px-2 py-2 text-end align-bottom font-semibold"
const cell = "px-2 py-3 text-end tabular-nums whitespace-nowrap"

function CompareTable({ data }: { data: PivotCompare }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const dzd = t("common.dzd")
  const sources = COST_SOURCES.filter((source) => data.pivots.some((row) => source.id in row.totals_dzd))
  const money = (row: PivotCompareRow, value: string | null, digits: 0 | 2 = 0) => (
    <bdi>{shownMoney(row, value, lang, t, digits)}</bdi>
  )
  /** A total or ratio, with "Partial" under it when some of its items have no price. */
  const figure = (row: PivotCompareRow, value: string | null, unpriced: number, digits: 0 | 2 = 0) => (
    <span className="flex flex-col items-end gap-1">
      {money(row, value, digits)}
      {value !== null || row.money_hidden === true ? <PartialTag items={unpriced} /> : null}
    </span>
  )
  return (
    <section className={cardClass}>
      <div className="mb-2 flex items-center justify-between gap-3">
        <p className="text-[12px] text-mut">{t("pivotCosts.compareNote", { unit: dzd })}</p>
        <Tag kind="calculated" />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead className="text-[12px] text-mut">
            <tr className="border-b border-line">
              <th className="py-2 pe-2 text-start align-bottom font-semibold">{t("pivotCosts.pivot")}</th>
              <th className={head}>{t("pivotCosts.total")}</th>
              <th className={head}>{`${dzd}/${UNIT_HA}`}</th>
              <th className={head}>{`${dzd}/${UNIT_MM}`}</th>
              <th className={head}>{UNIT_L_H}</th>
              <th className={head}>{UNIT_MM}</th>
              {sources.map((source) => (
                <th key={source.id} className={head}>
                  {t(`pivotCosts.sources.${source.id}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.pivots.map((row) => (
              <tr key={row.block_id} className="border-b border-line last:border-b-0">
                <td className="py-1 pe-2">
                  <Link
                    to={`/blocks/${row.block_id}/pivot-costs`}
                    className="inline-flex min-h-11 items-center font-semibold whitespace-nowrap text-pri"
                  >
                    {row.block_name}
                  </Link>
                  {!row.genset_counted ? (
                    <p className="pb-1 text-[12px] text-amb">{t("pivotCosts.rowGenset")}</p>
                  ) : null}
                </td>
                <td className={cn(cell, "font-semibold")}>{figure(row, row.total_dzd, row.unpriced_count)}</td>
                <td className={cell}>{figure(row, row.per_ha_dzd, row.unpriced_count)}</td>
                <td className={cell}>{figure(row, row.per_mm_dzd, row.per_mm_unpriced_count, 2)}</td>
                <td className={cell}>{num(row.diesel_l_h, 2)}</td>
                <td className={cell}>{num(row.mm_applied, 1)}</td>
                {sources.map((source) => (
                  <td key={source.id} className={cell}>
                    <span className="flex flex-col items-end gap-1">
                      {money(row, source.id in row.totals_dzd ? row.totals_dzd[source.id] : null)}
                      {source.id === "genset" && row.genset_estimated ? <Tag kind="estimated" /> : null}
                    </span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-[12px] text-mut">{t("pivotCosts.perMmNote")}</p>
      {data.pivots.some((row) => row.genset_estimated) ? (
        <p className="mt-1 text-[12px] text-amb">{t("costs.gensetEstimated")}</p>
      ) : null}
    </section>
  )
}

function CompareBody({ period }: { period: Period | null }) {
  const { t } = useTranslation()
  const { currentFarmId } = useAuth()
  const query = usePivotCompare(currentFarmId, period)
  if (period === null) {
    return <p className={cn(cardClass, "text-[13px] text-mut")}>{t("pivotCosts.chooseDates")}</p>
  }
  if (query.isPending) return <div className="h-60 animate-pulse rounded-2xl bg-[#E5E7EB]" />
  if (query.isError) {
    return (
      <section className={cn(cardClass, "text-center")}>
        <p className="text-[13px]">{t("common.loadError")}</p>
        <button type="button" className={cn(primaryButton, "mt-3")} onClick={() => void query.refetch()}>
          {t("common.retry")}
        </button>
      </section>
    )
  }
  if (query.data.pivots.length === 0) {
    return <p className={cn(cardClass, "text-[13px] text-mut")}>{t("pivotCosts.noPivots")}</p>
  }
  const missing = [...new Set(query.data.pivots.flatMap((row) => row.missing_prices))]
  return (
    <>
      <FixedCostNotes labourCounted={query.data.labour_counted} equipmentCounted={query.data.equipment_counted} />
      <MissingPricesPanel names={missing} />
      <CompareTable data={query.data} />
    </>
  )
}

/** Compare pivots (D-132): one row per pivot the person may see. */
export function ComparePivotsPage() {
  const { t } = useTranslation()
  const { access, currentFarmId } = useAuth()
  const startsQuery = useSeasonStarts(currentFarmId)
  // Farm page: seasons in the farm default; each pivot is read in its crop's season (D-142).
  const [picked, setPeriod] = useState<Period | null | undefined>(undefined)
  const current = startsQuery.data?.default_current ?? null
  const period: Period | null = picked !== undefined ? picked : current === null ? null : { season: current }
  return (
    <div className="flex flex-col gap-4 lg:gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={crumbClass}>{t("nav.pivotCosts")}</p>
          <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{t("pivotCosts.compare")}</h1>
        </div>
        <ExportButton template="pivot_costs" />
      </header>
      {canSee(access, "pivots_gensets") ? (
        <>
          {current !== null ? (
            <PeriodPicker
              key={current}
              onChange={setPeriod}
              current={current}
              start={startsQuery.data?.default ?? DEFAULT_START}
            />
          ) : null}
          <CompareBody period={period} />
        </>
      ) : (
        <p className={cn(cardClass, "text-[13px]")}>{t("pivots.overview.noPart")}</p>
      )}
    </div>
  )
}
