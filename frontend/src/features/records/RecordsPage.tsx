import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useMemo, useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Link, useNavigate } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang, type BlockListItem } from "../blocks/types"
import { operationTypeKey, unitLabel } from "../journal/display"
import type { OperationType, ProductUnit } from "../journal/types"
import type { FarmClock } from "../soilwater/types"
import { asNumber, farmToday, formatMediumDate } from "../weather/format"
import {
  ChoiceChip,
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { IfCanAdd } from "../../components/IfCanAdd"
import { ExportButton } from "../exports/ExportButton"
import { DateInput } from "../../components/DateInput"
import { seasonBounds, seasonOf } from "../seasons/seasons"

type Tab = "spray" | "fertiliser" | "irrigation" | "products"
type Period = "this" | "last" | "custom"

type RecordBlock = { id: string; name: string }
type RecordProduct = {
  name: string
  rate: string
  rate_unit: string
  rate_basis: string
  total_qty: string
  total_unit: string
}
type SprayRecord = {
  operation_id: string
  date: string
  start_at: string | null
  blocks: RecordBlock[]
  type: string
  target: string | null
  products: RecordProduct[]
  applicators: string[]
  harvest_from: string | null
  missing: string[]
  warnings: string[]
  status: "audit_ready" | "incomplete"
}
type SprayOut = {
  summary: {
    records: number
    missing_fields: number
    blocks_in_phi: number
    blocks_reentry_closed: number
  }
  records: SprayRecord[]
}
type FertiliserRecord = {
  /** One of the two: an operation, or a pivot fertigation log (D-128). */
  operation_id: string | null
  pivot_log_id?: string | null
  date: string
  blocks: RecordBlock[]
  type: string
  products: RecordProduct[]
  n_kg_ha: string | null
  p2o5_kg_ha: string | null
  k2o_kg_ha: string | null
  missing: string[]
  status: "audit_ready" | "incomplete"
}
type FertiliserOut = {
  summary: {
    n_kg_ha: string | null
    p2o5_kg_ha: string | null
    k2o_kg_ha: string | null
    missing_fields: number
    /** not_enough_data when a block that received nutrients has no net area (D-128). */
    label?: "calculated" | "not_enough_data"
  }
  records: FertiliserRecord[]
}
type IrrigationRecord = {
  event_id: string
  date: string
  blocks: RecordBlock[]
  valves: number
  duration_min: number
  depth_mm: string
  volume_m3: string
}
type IrrigationOut = {
  summary: { events: number; volume_m3: string }
  records: IrrigationRecord[]
}
type ProductRow = {
  id: string
  name: string
  kind: string
  unit: string
  nutrient_n_pct: string | null
  nutrient_p2o5_pct: string | null
  nutrient_k2o_pct: string | null
  preharvest_interval_days: number | null
  reentry_h: number | null
}

const thClass = "py-2 pe-3 text-start font-semibold"

function Tile({
  label,
  value,
  unit,
  note,
  short = false,
}: {
  label: string
  value: string
  unit?: string
  note?: string
  /** The server said not_enough_data: say so instead of "calculated". */
  short?: boolean
}) {
  const { t } = useTranslation()
  return (
    <div className="rounded-xl bg-white/70 p-3">
      <p className="flex items-center gap-2 text-[12px] text-mut">
        {label}
        <span
          className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${short ? "bg-[#EEF0EE] text-mut" : "bg-mint text-pri"}`}
        >
          {t(short ? "records.notEnoughData" : "weather.calculated")}
        </span>
      </p>
      <p className="mt-1 text-[20px] font-bold" dir="ltr">
        {value}
        {unit !== undefined ? <span className="ms-1 text-[12px] font-normal text-mut">{unit}</span> : null}
      </p>
      {note !== undefined ? <p className="text-[12px] text-mut">{note}</p> : null}
    </div>
  )
}

function StatusPill({ status, missing }: { status: string; missing: string[] }) {
  const { t } = useTranslation()
  const ready = status === "audit_ready"
  return (
    <span
      title={missing.map((code) => t(code)).join(", ")}
      className={`inline-flex rounded-full px-2 py-0.5 text-[12px] font-semibold ${
        ready ? "bg-mint text-pri" : "bg-[#FEF3C7] text-amb"
      }`}
    >
      {ready ? t("records.status.ready") : t("records.status.incomplete", { count: missing.length })}
    </span>
  )
}

function Empty({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <p className="text-[15px] font-bold">{title}</p>
      <p className="max-w-[460px] text-[13px] text-mut">{text}</p>
      {action}
    </div>
  )
}

export function RecordsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<Tab>("spray")
  const [period, setPeriod] = useState<Period>("this")
  const [customFrom, setCustomFrom] = useState("")
  const [customTo, setCustomTo] = useState("")
  const [chosen, setChosen] = useState<string[]>([])
  const [choosing, setChoosing] = useState(false)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== "",
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== "",
  })
  const today = farmQuery.data !== undefined ? farmToday(farmQuery.data.timezone) : null
  // This and last season: the farm season, September to August (D-142).
  const year = today !== null ? seasonOf(today) : null

  const range = useMemo(() => {
    if (year === null) return null
    if (period === "this") return seasonBounds(year)
    if (period === "last") return seasonBounds(year - 1)
    if (customFrom === "" || customTo === "") return null
    return { from: customFrom, to: customTo }
  }, [year, period, customFrom, customTo])

  const query = useMemo(() => {
    if (range === null) return null
    const params = new URLSearchParams({ from: range.from, to: range.to })
    for (const id of chosen) params.append("block_id", id)
    return params.toString()
  }, [range, chosen])

  const recordsQuery = useQuery({
    queryKey: ["records", farmId, tab, query],
    queryFn: () => apiGet<SprayOut | FertiliserOut | IrrigationOut>(`/v1/farms/${farmId}/records/${tab}?${query}`),
    enabled: farmId !== "" && query !== null && tab !== "products",
  })
  const productsQuery = useQuery({
    queryKey: ["products", farmId],
    queryFn: () => apiGet<{ products: ProductRow[] }>(`/v1/farms/${farmId}/products`),
    enabled: farmId !== "" && tab === "products",
  })

  const blocks = blocksQuery.data ?? []
  const firstBlock = chosen[0] ?? blocks[0]?.id ?? null
  const newEntryType: OperationType | null =
    tab === "spray" ? "crop_protection_spray" : tab === "fertiliser" ? "fertigation" : null

  function openNew() {
    if (firstBlock === null) {
      void navigate("/blocks")
      return
    }
    if (tab === "irrigation") {
      void navigate(`/blocks/${firstBlock}/soil-water/log`)
      return
    }
    void navigate(`/blocks/${firstBlock}/journal?new=${newEntryType ?? ""}`)
  }

  const num = (value: string | null | undefined, decimals = 1) => formatNumber(asNumber(value ?? null), decimals, lang)
  const date = (value: string | null) => (value === null ? "—" : formatMediumDate(value, lang))
  const blockNames = (rows: RecordBlock[]) =>
    rows.map((row) => (
      <Link key={row.id} to={`/blocks/${row.id}/journal`} className="font-semibold text-pri hover:underline">
        {row.name}
      </Link>
    ))
  const productText = (rows: RecordProduct[]) =>
    rows.length === 0
      ? "—"
      : rows
          .map(
            (row) =>
              `${row.name} ${formatNumber(asNumber(row.total_qty), 2, lang)} ${unitLabel(row.total_unit as ProductUnit, t)}`,
          )
          .join(" · ")

  const newLabel =
    tab === "spray"
      ? t("records.newSpray")
      : tab === "fertiliser"
        ? t("records.newFertiliser")
        : tab === "irrigation"
          ? t("records.newIrrigation")
          : null
  const newPart = tab === "irrigation" ? "irrigation_fertigation" : "pests_spraying"

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        crumb={t("nav.farm")}
        title={t("records.title")}
        sub={t("records.sub")}
        actions={
          <>
            <button type="button" className={outlineBtn} onClick={() => setTab("products")}>
              {t("records.tabs.products")}
            </button>
            {newLabel !== null ? (
              <IfCanAdd part={newPart} action="add_logs">
                <button type="button" className={primaryBtn} onClick={openNew}>
                  {newLabel}
                </button>
              </IfCanAdd>
            ) : null}
          </>
        }
      />

      <nav className="flex gap-1 border-b border-line">
        {(["spray", "fertiliser", "irrigation", "products"] as Tab[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px px-3 py-2 text-[13px] font-semibold ${
              tab === key ? "border-b-2 border-pri text-text" : "text-mut"
            }`}
          >
            {t(`records.tabs.${key}`)}
          </button>
        ))}
      </nav>

      {tab !== "products" ? (
        <div className="flex flex-wrap items-center gap-2">
          <ChoiceChip selected={period === "this"} onClick={() => setPeriod("this")}>
            {t("records.period.this")}
          </ChoiceChip>
          <ChoiceChip selected={period === "last"} onClick={() => setPeriod("last")}>
            {t("records.period.last")}
          </ChoiceChip>
          <ChoiceChip selected={period === "custom"} onClick={() => setPeriod("custom")}>
            {t("records.period.custom")}
          </ChoiceChip>
          {period === "custom" ? (
            <>
              <DateInput dir="ltr" className={`${fieldClass} w-[150px]`} value={customFrom} onChange={(e) => setCustomFrom(e.target.value)} />
              <DateInput dir="ltr" className={`${fieldClass} w-[150px]`} value={customTo} onChange={(e) => setCustomTo(e.target.value)} />
            </>
          ) : null}
          <span className="mx-1 h-5 w-px bg-line" />
          <ChoiceChip
            selected={chosen.length === 0}
            onClick={() => {
              setChosen([])
              setChoosing(false)
            }}
          >
            {t("records.blocks.all")}
          </ChoiceChip>
          <ChoiceChip selected={chosen.length > 0 || choosing} onClick={() => setChoosing(!choosing)}>
            {t("records.blocks.choose")}
          </ChoiceChip>
        </div>
      ) : null}

      {choosing && tab !== "products" ? (
        <div className="flex flex-wrap gap-2">
          {blocks.map((block) => {
            const on = chosen.includes(block.id)
            return (
              <ChoiceChip
                key={block.id}
                selected={on}
                onClick={() => setChosen(on ? chosen.filter((id) => id !== block.id) : [...chosen, block.id])}
              >
                {block.name}
              </ChoiceChip>
            )
          })}
        </div>
      ) : null}

      {tab === "products" ? (
        productsQuery.isPending ? (
          <PageSkeleton />
        ) : productsQuery.isError ? (
          <LoadError onRetry={() => void productsQuery.refetch()} />
        ) : (
          <section className={cardClass}>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[15px] font-bold">{t("records.tabs.products")}</h2>
              <Link to="/settings/inventories" className={`inline-flex items-center ${outlineBtn}`}>
                {t("records.products.manage")}
              </Link>
            </div>
            {productsQuery.data.products.length === 0 ? (
              <Empty title={t("records.products.emptyTitle")} text={t("records.products.emptyText")} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-[13px]">
                  <thead className="text-[12px] uppercase tracking-wide text-mut">
                    <tr className="border-b border-line">
                      <th className={thClass}>{t("records.products.colName")}</th>
                      <th className={thClass}>{t("records.products.colKind")}</th>
                      <th className={thClass}>{t("records.colNpk")}</th>
                      <th className={thClass}>{t("records.products.colPhi")}</th>
                      <th className={thClass}>{t("records.products.colReentry")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {productsQuery.data.products.map((row) => (
                      <tr key={row.id} className="border-b border-line last:border-b-0">
                        <td className="py-2.5 pe-3 font-semibold">{row.name}</td>
                        <td className="py-2.5 pe-3 text-mut">{t(`records.products.kinds.${row.kind}`)}</td>
                        <td className="py-2.5 pe-3" dir="ltr">
                          {[row.nutrient_n_pct, row.nutrient_p2o5_pct, row.nutrient_k2o_pct]
                            .map((v) => (v === null ? "—" : num(v, 1)))
                            .join(" · ")}
                        </td>
                        <td className="py-2.5 pe-3">
                          {row.preharvest_interval_days === null ? "—" : t("records.products.days", { count: row.preharvest_interval_days })}
                        </td>
                        <td className="py-2.5 pe-3">
                          {row.reentry_h === null ? "—" : t("records.products.hours", { count: row.reentry_h })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )
      ) : recordsQuery.isPending && query !== null ? (
        <PageSkeleton />
      ) : recordsQuery.isError ? (
        <LoadError
          onRetry={() => void queryClient.invalidateQueries({ queryKey: ["records", farmId, tab] })}
        />
      ) : recordsQuery.data === undefined ? (
        <p className="text-[13px] text-mut">{t("records.period.pickDates")}</p>
      ) : tab === "spray" ? (
        (() => {
          const data = recordsQuery.data as SprayOut
          return (
            <>
              <div className="grid grid-cols-4 gap-3">
                <Tile label={t("records.spray.count")} value={String(data.summary.records)} />
                <Tile label={t("records.missingFields")} value={String(data.summary.missing_fields)} note={t("records.notReady")} />
                <Tile label={t("records.spray.inPhi")} value={String(data.summary.blocks_in_phi)} />
                <Tile label={t("records.spray.reentry")} value={String(data.summary.blocks_reentry_closed)} />
              </div>
              <section className={cardClass}>
                <h2 className="mb-3 text-[15px] font-bold">{t("records.spray.title")}</h2>
                {data.records.length === 0 ? (
                  <Empty
                    title={t("records.spray.emptyTitle")}
                    text={t("records.spray.emptyText")}
                    action={<IfCanAdd part="pests_spraying" action="add_logs"><button type="button" className={primaryBtn} onClick={openNew}>{t("records.newSpray")}</button></IfCanAdd>}
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[900px] text-[13px]">
                      <thead className="text-[12px] uppercase tracking-wide text-mut">
                        <tr className="border-b border-line">
                          <th className={thClass}>{t("records.spray.colStart")}</th>
                          <th className={thClass}>{t("records.colBlocks")}</th>
                          <th className={thClass}>{t("records.colProducts")}</th>
                          <th className={thClass}>{t("records.spray.colReason")}</th>
                          <th className={thClass}>{t("records.spray.colApplicator")}</th>
                          <th className={thClass}>{t("records.spray.colHarvestFrom")}</th>
                          <th className={thClass}>{t("records.colStatus")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.records.map((row) => (
                          <tr key={row.operation_id} className="border-b border-line align-top last:border-b-0">
                            <td className="py-2.5 pe-3">{date(row.date)}</td>
                            <td className="py-2.5 pe-3">{blockNames(row.blocks)}</td>
                            <td className="py-2.5 pe-3">{productText(row.products)}</td>
                            <td className="py-2.5 pe-3">
                              {t(operationTypeKey(row.type as OperationType))}
                              {row.target !== null ? <span className="block text-[12px] text-mut">{row.target}</span> : null}
                            </td>
                            <td className="py-2.5 pe-3">{row.applicators.length > 0 ? row.applicators.join(", ") : "—"}</td>
                            <td className="py-2.5 pe-3">{date(row.harvest_from)}</td>
                            <td className="py-2.5">
                              <StatusPill status={row.status} missing={row.missing} />
                              {row.warnings.map((code) => (
                                <span key={code} className="mt-1 block text-[12px] text-amb">
                                  {t(code)}
                                </span>
                              ))}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )
        })()
      ) : tab === "fertiliser" ? (
        (() => {
          const data = recordsQuery.data as FertiliserOut
          const kgHa = t("records.kgHa")
          const short = data.summary.label === "not_enough_data"
          return (
            <>
              <div className="grid grid-cols-4 gap-3">
                <Tile
                  label={t("records.fert.n")}
                  value={num(data.summary.n_kg_ha)}
                  unit={short ? undefined : kgHa}
                  short={short}
                  note={t(short ? "records.fert.needsNetArea" : "records.fert.areaWeighted")}
                />
                <Tile label={t("records.fert.p")} value={num(data.summary.p2o5_kg_ha)} unit={short ? undefined : kgHa} short={short} />
                <Tile label={t("records.fert.k")} value={num(data.summary.k2o_kg_ha)} unit={short ? undefined : kgHa} short={short} />
                <Tile label={t("records.missingFields")} value={String(data.summary.missing_fields)} />
              </div>
              <section className={cardClass}>
                <h2 className="mb-3 text-[15px] font-bold">{t("records.fert.title")}</h2>
                {data.records.length === 0 ? (
                  <Empty
                    title={t("records.fert.emptyTitle")}
                    text={t("records.fert.emptyText")}
                    action={<IfCanAdd part="pests_spraying" action="add_logs"><button type="button" className={primaryBtn} onClick={openNew}>{t("records.newFertiliser")}</button></IfCanAdd>}
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[900px] text-[13px]">
                      <thead className="text-[12px] uppercase tracking-wide text-mut">
                        <tr className="border-b border-line">
                          <th className={thClass}>{t("records.colDate")}</th>
                          <th className={thClass}>{t("records.colBlocks")}</th>
                          <th className={thClass}>{t("records.colProducts")}</th>
                          <th className={thClass}>{t("records.fert.colMethod")}</th>
                          <th className={thClass}>{t("records.colNpk")}</th>
                          <th className={thClass}>{t("records.colStatus")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.records.map((row) => (
                          <tr key={row.operation_id ?? row.pivot_log_id ?? row.date} className="border-b border-line align-top last:border-b-0">
                            <td className="py-2.5 pe-3">{date(row.date)}</td>
                            <td className="py-2.5 pe-3">{blockNames(row.blocks)}</td>
                            <td className="py-2.5 pe-3">{productText(row.products)}</td>
                            <td className="py-2.5 pe-3">
                              {row.type === "pivot_fertigation" ? t("records.fert.pivotFertigation") : t(operationTypeKey(row.type as OperationType))}
                            </td>
                            <td className="py-2.5 pe-3" dir="ltr">
                              {[row.n_kg_ha, row.p2o5_kg_ha, row.k2o_kg_ha].map((v) => num(v)).join(" · ")}
                            </td>
                            <td className="py-2.5"><StatusPill status={row.status} missing={row.missing} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )
        })()
      ) : (
        (() => {
          const data = recordsQuery.data as IrrigationOut
          return (
            <>
              <div className="grid grid-cols-4 gap-3">
                <Tile label={t("records.irr.count")} value={String(data.summary.events)} />
                <Tile label={t("records.irr.volume")} value={num(data.summary.volume_m3, 0)} unit="m³" />
              </div>
              <section className={cardClass}>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-[15px] font-bold">{t("records.irr.title")}</h2>
                  <ExportButton template="irrigation_log" />
                </div>
                {data.records.length === 0 ? (
                  <Empty title={t("records.irr.emptyTitle")} text={t("records.irr.emptyText")} />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[760px] text-[13px]">
                      <thead className="text-[12px] uppercase tracking-wide text-mut">
                        <tr className="border-b border-line">
                          <th className={thClass}>{t("records.colDate")}</th>
                          <th className={thClass}>{t("records.colBlocks")}</th>
                          <th className={thClass}>{t("records.irr.colValves")}</th>
                          <th className={thClass}>{t("records.irr.colDuration")}</th>
                          <th className={thClass}>{t("records.irr.colDepth")}</th>
                          <th className={thClass}>{t("records.irr.colVolume")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.records.map((row) => (
                          <tr key={row.event_id} className="border-b border-line last:border-b-0">
                            <td className="py-2.5 pe-3">{date(row.date)}</td>
                            <td className="py-2.5 pe-3">{blockNames(row.blocks)}</td>
                            <td className="py-2.5 pe-3" dir="ltr">{row.valves}</td>
                            <td className="py-2.5 pe-3" dir="ltr">{row.duration_min} min</td>
                            <td className="py-2.5 pe-3" dir="ltr">{num(row.depth_mm)} mm</td>
                            <td className="py-2.5 pe-3" dir="ltr">{num(row.volume_m3)} m³</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )
        })()
      )}
    </div>
  )
}
