import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useNavigate, useParams } from "react-router"
import { Drawer } from "../../components/Drawer"
import { SatelliteMap } from "../../components/map/SatelliteMap"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang, type BlockDetail } from "../blocks/types"
import { asNumber } from "../weather/format"
import { LoadError, PageHeader, PageSkeleton, cardClass, outlineBtn, primaryBtn } from "../weather/ui"
import { TrapForm } from "./TrapForm"
import { STATUS_COLOR, STATUS_PILL, type TrapList } from "./types"
import { IfCanAdd } from "../../components/IfCanAdd"

export function PestsPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId = "" } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)

  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== "",
  })
  const trapsQuery = useQuery({
    queryKey: ["traps", blockId],
    queryFn: () => apiGet<TrapList>(`/v1/blocks/${blockId}/traps`),
    enabled: blockId !== "",
  })

  if (blockQuery.isPending || trapsQuery.isPending) return <PageSkeleton />
  if (blockQuery.isError || trapsQuery.isError) {
    return (
      <LoadError
        onRetry={() => {
          void blockQuery.refetch()
          void trapsQuery.refetch()
        }}
      />
    )
  }
  const block = blockQuery.data
  const { traps, pressure } = trapsQuery.data
  const points = traps
    .filter((trap) => trap.active && trap.lat !== null && trap.lon !== null)
    .map((trap) => ({
      id: trap.id,
      lat: Number(trap.lat),
      lon: Number(trap.lon),
      color: STATUS_COLOR[trap.status],
      label: `${trap.name} · ${trap.pest}`,
    }))
  const num = (value: string | number | null, digits = 1) =>
    value === null ? "—" : formatNumber(typeof value === "number" ? value : asNumber(value), digits, lang)

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={`${t("nav.blocks")} › ${block.name}`}
        title={t("pests.title")}
        sub={t("pests.sub")}
        actions={
          <IfCanAdd part="pests_spraying" action="add_logs">
            <button type="button" className={primaryBtn} onClick={() => setAdding(true)}>
              {t("pests.addTrap")}
            </button>
          </IfCanAdd>
        }
      />
      <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] gap-4">
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">{t("pests.trapMap")}</h2>
          <SatelliteMap
            height={400}
            blocks={[{ id: block.id, name: block.name, outline: block.outline }]}
            fitTo={block.outline}
            points={points}
            onPointClick={(id) => void navigate(`/blocks/${blockId}/pests/traps/${id}`)}
          />
          <p className="mt-2 text-[12px] text-mut">{t("pests.mapHint")}</p>
        </section>
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">{t("pests.pressure")}</h2>
          {pressure.length === 0 ? (
            <div className="flex flex-col items-center gap-2 py-8 text-center">
              <p className="font-bold">{t("pests.noTraps")}</p>
              <p className="text-mut">{t("pests.noTrapsHint")}</p>
              <IfCanAdd part="pests_spraying" action="add_logs">
                <button type="button" className={outlineBtn} onClick={() => setAdding(true)}>
                  {t("pests.addTrap")}
                </button>
              </IfCanAdd>
            </div>
          ) : (
            <ul className="flex flex-col divide-y divide-line">
              {pressure.map((row) => (
                <li key={row.pest} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="font-semibold">{row.pest}</p>
                    <p className="text-[12px] text-mut">
                      {t("pests.pressureLine", { above: row.traps_above, traps: row.traps })}
                    </p>
                  </div>
                  <div className="text-end">
                    <p className="font-bold" dir="ltr">{row.latest_total}</p>
                    <p className="text-[11px] text-mut">{t("pests.latestTotal")}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <section className={cardClass}>
        <h2 className="mb-2 text-[15px] font-bold">{t("pests.traps")}</h2>
        <table className="w-full text-[13px]">
          <thead className="text-[11px] uppercase tracking-wide text-mut">
            <tr className="border-b border-line">
              <th className="py-2 text-start">{t("pests.cols.trap")}</th>
              <th className="py-2 text-start">{t("pests.cols.pest")}</th>
              <th className="py-2 text-start">{t("pests.cols.countToday")}</th>
              <th className="py-2 text-start">{t("pests.cols.threshold")}</th>
              <th className="py-2 text-start">{t("pests.cols.trend")}</th>
              <th className="py-2 text-start">{t("pests.cols.status")}</th>
            </tr>
          </thead>
          <tbody>
            {traps.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-4 text-center font-semibold">
                  {t("pests.noTraps")}
                </td>
              </tr>
            ) : (
              traps.map((trap) => (
                <tr key={trap.id} className={`border-b border-line last:border-b-0 ${trap.active ? "" : "opacity-50"}`}>
                  <td className="py-2.5">
                    <Link to={`/blocks/${blockId}/pests/traps/${trap.id}`} className="font-semibold text-pri">
                      {trap.name}
                    </Link>
                  </td>
                  <td className="py-2.5">{trap.pest}</td>
                  <td className="py-2.5" dir="ltr">{trap.count_today ?? "—"}</td>
                  <td className="py-2.5" dir="ltr">{num(trap.threshold, 2)}</td>
                  <td className="py-2.5" dir="ltr">
                    {trap.trend_pct === null ? "—" : `${asNumber(trap.trend_pct)! > 0 ? "+" : ""}${num(trap.trend_pct)} %`}
                  </td>
                  <td className="py-2.5">
                    <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS_PILL[trap.status]}`}>
                      {trap.active ? t(`pests.status.${trap.status}`) : t("pests.status.inactive")}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
      <Drawer open={adding} onOpenChange={setAdding} crumb={t("pests.title")} title={t("pests.addTrap")}>
        {adding ? (
          <TrapForm
            blockId={blockId}
            blockName={block.name}
            outline={block.outline}
            trap={null}
            onSaved={(saved) => {
              void queryClient.invalidateQueries({ queryKey: ["traps", blockId] })
              void navigate(`/blocks/${blockId}/pests/traps/${saved.trap.id}`)
            }}
            onClose={() => setAdding(false)}
          />
        ) : null}
      </Drawer>
    </div>
  )
}
