import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { canSee } from "../../lib/access"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_M } from "../../lib/units"
import { activeLang, type BlockListItem } from "../blocks/types"
import { shownMoney } from "../inventories/money"
import { asNumber, formatMediumDate } from "../weather/format"
import { cardClass } from "../weather/ui"
import type { Machine } from "./types"

/** What was entered about the machine: fuel, width, wear parts, block, purchase (D-129). */
export function MachineFacts({ machine }: { machine: Machine }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { access } = useAuth()
  const blocksQuery = useQuery({
    queryKey: ["blocks", machine.farm_id],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${machine.farm_id}/blocks`),
    enabled: machine.assigned_block_id !== null && canSee(access, "blocks_maps"),
  })
  const block = blocksQuery.data?.find((item) => item.id === machine.assigned_block_id)
  const facts: { label: string; value: string | null }[] = [
    {
      label: t("team.machines.fuelType"),
      value: machine.fuel_type === null ? null : t(`team.machines.fuelTypes.${machine.fuel_type}`),
    },
    {
      label: t("team.machines.workingWidth"),
      value:
        machine.working_width_m === null
          ? null
          : `${formatNumber(asNumber(machine.working_width_m), 2, lang)} ${UNIT_M}`,
    },
    { label: t("team.machines.wearParts"), value: machine.wear_parts },
    { label: t("team.machines.assignedBlock"), value: block?.name ?? null },
    {
      label: t("team.machines.purchasePrice"),
      value:
        machine.purchase_dzd !== null
          ? `${shownMoney(machine, machine.purchase_dzd, lang, t)} ${t("common.dzd")}`
          : machine.money_hidden === true
            ? t("access.hidden")
            : null,
    },
    {
      label: t("team.machines.purchaseDate"),
      value: machine.purchase_date === null ? null : formatMediumDate(machine.purchase_date, lang),
    },
  ]
  const shown = facts.filter((fact) => fact.value !== null)
  if (shown.length === 0) return null
  return (
    <section className={cardClass}>
      <h2 className="text-[15px] font-bold">{t("team.machines.details")}</h2>
      <dl className="mt-2 grid grid-cols-1 gap-3 text-[13px] sm:grid-cols-2">
        {shown.map((fact) => (
          <div key={fact.label} className="min-w-0">
            <dt className="text-[12px] text-mut">{fact.label}</dt>
            <dd className="font-semibold break-words whitespace-pre-line">{fact.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
