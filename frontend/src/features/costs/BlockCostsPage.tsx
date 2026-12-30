import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams } from "react-router"
import { apiGet } from "../../lib/api"
import { activeLang, type BlockDetail } from "../blocks/types"
import { operationTypeKey } from "../journal/display"
import { shownMoney } from "../inventories/money"
import type { BlockCosts } from "../inventories/types"
import { formatMediumDate } from "../weather/format"
import { LoadError, PageSkeleton, cardClass } from "../weather/ui"
import { Tag } from "../pivots/ui"
import { useAuth } from "../../app/auth"
import { SeasonPicker } from "../seasons/SeasonPicker"
import { startForCrop, useSeasonStarts } from "../seasons/seasons"
import { FixedCostNotes, MissingPricesPanel, PartialTag, UnitMismatchesPanel } from "./panels"

const SOURCES = ["product", "water", "labour", "machine", "fuel", "diesel", "genset", "energy"] as const

export function BlockCostsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId } = useParams()
  // null = the season today falls in for this block's crop (D-142).
  const [season, setSeason] = useState<number | null>(null)
  const { currentFarmId } = useAuth()
  const startsQuery = useSeasonStarts(currentFarmId)

  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined,
  })
  const costsQuery = useQuery({
    queryKey: ["block-costs", blockId, season],
    queryFn: () =>
      apiGet<BlockCosts>(`/v1/blocks/${blockId}/costs${season === null ? "" : `?season=${season}`}`),
    enabled: blockId !== undefined,
  })

  if (blockId === undefined) return null
  const cropStart = startForCrop(startsQuery.data, blockQuery.data?.crop?.id)
  const cropCurrent = startsQuery.data?.crops.find((c) => c.crop_id === blockQuery.data?.crop?.id)?.current
  const shownSeason = season ?? costsQuery.data?.season ?? null

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <p className="text-[12px] font-semibold uppercase tracking-wide text-mut">
            {t("costs.title")}
          </p>
          <h1 className="text-[24px] font-bold leading-tight">
            {blockQuery.data?.name ?? t("costs.blockTitle")}
          </h1>
          <Link to="/costs" className="text-[12px] font-semibold text-pri">
            {t("costs.allBlocks")}
          </Link>
        </div>
        {shownSeason !== null ? (
          <SeasonPicker
            label={t("costs.season")}
            value={shownSeason}
            current={cropCurrent ?? startsQuery.data?.default_current ?? shownSeason}
            start={cropStart}
            onChange={setSeason}
          />
        ) : null}
      </div>

      {costsQuery.isLoading ? <PageSkeleton /> : null}
      {costsQuery.isError || costsQuery.data === undefined ? (
        !costsQuery.isLoading ? <LoadError onRetry={() => void costsQuery.refetch()} /> : null
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <div className={cardClass}>
              <p className="text-[12px] text-mut">{t("costs.total")}</p>
              <p className="mt-2 text-[22px] font-bold" dir="ltr">
                {shownMoney(costsQuery.data, costsQuery.data.total_dzd, lang, t)} {t("common.dzd")}
              </p>
              <PartialTag items={costsQuery.data.unpriced_count} />
            </div>
            <div className={cardClass}>
              <p className="text-[12px] text-mut">{t("costs.perHa")}</p>
              <p className="mt-2 text-[22px] font-bold" dir="ltr">
                {shownMoney(costsQuery.data, costsQuery.data.per_ha_dzd, lang, t)} {t("common.dzd")}
              </p>
              <PartialTag items={costsQuery.data.unpriced_count} />
            </div>
          </div>

          <FixedCostNotes
            labourCounted={costsQuery.data.labour_counted}
            equipmentCounted={costsQuery.data.equipment_counted}
          />

          {costsQuery.data.genset_estimated ? (
            <p className="text-[12px] text-amb">{t("costs.gensetEstimated")}</p>
          ) : null}
          {!costsQuery.data.genset_counted ? (
            <p className="text-[12px] text-amb">{t("costs.gensetNotSplit")}</p>
          ) : null}

          <section className={cardClass}>
            <h2 className="text-[14px] font-bold">{t("costs.bySource")}</h2>
            <ul className="mt-2 flex flex-col gap-1 text-[13px]">
              {SOURCES.filter((source) => costsQuery.data.by_source[source] !== undefined).map(
                (source) => (
                  <li key={source} className="flex items-center justify-between">
                    <span className="flex items-center gap-2">
                      {t(`costs.sources.${source}`)}
                      {source === "genset" && costsQuery.data.genset_estimated ? <Tag kind="estimated" /> : null}
                    </span>
                    <span dir="ltr">
                      {shownMoney(costsQuery.data, costsQuery.data.by_source[source], lang, t)} {t("common.dzd")}
                    </span>
                  </li>
                ),
              )}
              {Object.keys(costsQuery.data.by_source).length === 0 ? (
                <li className="text-mut">{t("costs.empty")}</li>
              ) : null}
            </ul>
          </section>

          <section className={cardClass}>
            <h2 className="text-[14px] font-bold">{t("costs.byOperation")}</h2>
            {costsQuery.data.by_operation.length === 0 ? (
              <p className="px-2 py-6 text-center text-[13px] text-mut">{t("costs.empty")}</p>
            ) : (
              <div className="mt-2 overflow-x-auto">
                <table className="w-full min-w-[480px] text-start text-[13px]">
                  <thead className="text-[12px] uppercase tracking-wide text-mut">
                    <tr className="border-b border-line">
                      <th className="py-2 text-start font-semibold">{t("inventories.date")}</th>
                      <th className="py-2 text-start font-semibold">
                        {t("journal.operationType")}
                      </th>
                      <th className="py-2 text-end font-semibold">{t("costs.total")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {costsQuery.data.by_operation.map((row, index) => (
                      <tr
                        key={`${row.date}-${index}`}
                        className="border-b border-line last:border-b-0"
                      >
                        <td className="py-2" dir="ltr">
                          {formatMediumDate(row.date, lang)}
                        </td>
                        <td className="py-2">{t(operationTypeKey(row.type))}</td>
                        <td className="py-2 text-end" dir="ltr">
                          {shownMoney(row, row.dzd, lang, t)} {t("common.dzd")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {costsQuery.data.by_job.length > 0 ? (
            <section className={cardClass}>
              <h2 className="text-[14px] font-bold">{t("costs.byJob")}</h2>
              <ul className="mt-2 flex flex-col text-[13px]">
                {costsQuery.data.by_job.map((row) => (
                  <li
                    key={row.task_id}
                    className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-b-0"
                  >
                    <span className="min-w-0">
                      <span className="block font-semibold break-words">{row.title}</span>
                      <span className="text-[12px] text-mut">{formatMediumDate(row.date, lang)}</span>
                    </span>
                    <span className="shrink-0" dir="ltr">
                      {shownMoney(row, row.dzd, lang, t)} {t("common.dzd")}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <MissingPricesPanel names={costsQuery.data.missing_prices} />
          <UnitMismatchesPanel rows={costsQuery.data.unit_mismatches} />
        </>
      )}
    </div>
  )
}
