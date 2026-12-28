import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { activeLang } from "../blocks/types"
import type { UnitMismatch } from "../inventories/types"
import { resourceLabel } from "./labels"
import { formatMediumDate } from "../weather/format"

const amberPanel = "rounded-2xl border border-[#FDE68A] bg-[#FFFBEB] p-4"

/** Sources the farm leaves out of its totals (D-129). */
export function FixedCostNotes({
  labourCounted,
  equipmentCounted,
}: {
  labourCounted: boolean
  equipmentCounted: boolean
}) {
  const { t } = useTranslation()
  if (labourCounted && equipmentCounted) return null
  return (
    <div className="flex flex-wrap gap-2">
      {!labourCounted ? <FixedCostTag label={t("costs.labourFixed")} /> : null}
      {!equipmentCounted ? <FixedCostTag label={t("costs.equipmentFixed")} /> : null}
    </div>
  )
}

export function FixedCostTag({ label }: { label: string }) {
  return (
    <span className="inline-flex rounded-full bg-[#E5E7EB] px-2.5 py-1 text-[12px] font-semibold text-mut">
      {label}
    </span>
  )
}

/** Next to an amount that leaves out items without a price (D-133). Shows nothing at 0. */
export function PartialTag({ items }: { items: number }) {
  const { t } = useTranslation()
  if (items === 0) return null
  return (
    <span className="inline-flex rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[12px] font-semibold whitespace-nowrap text-amb">
      {t("costs.partial", { items })}
    </span>
  )
}

export function MissingPricesPanel({ names }: { names: string[] }) {
  const { t } = useTranslation()
  if (names.length === 0) return null
  const labels = names.map((entry) => resourceLabel(entry, t))
  return (
    <section className={amberPanel}>
      <h2 className="text-[13px] font-bold text-amb">{t("costs.missingTitle")}</h2>
      <p className="mt-1 text-[12px] text-mut">{labels.join(", ")}</p>
      <Link to="/settings/inventories?tab=costs" className="mt-2 inline-block text-[12px] font-semibold text-pri">
        {t("costs.missingLink")}
      </Link>
    </section>
  )
}

export function UnitMismatchesPanel({ rows }: { rows: UnitMismatch[] }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  if (rows.length === 0) return null
  return (
    <section className={amberPanel}>
      <h2 className="text-[13px] font-bold text-amb">{t("costs.unitsTitle")}</h2>
      <ul className="mt-1 flex flex-col gap-1">
        {rows.map((row) => (
          <li key={`${row.operation_id ?? row.pivot_log_id}-${row.product}`} className="text-[12px] text-mut">
            {t("costs.unitsRow", {
              product: row.product,
              op: row.operation_unit,
              prod: row.product_unit,
            })}{" "}
            <span dir="ltr">
              ({row.block_name}, {formatMediumDate(row.date, lang)})
            </span>
            <Link
              to={`/blocks/${row.block_id}/${row.pivot_log_id !== null ? "pivot-logs" : "journal"}`}
              className="ms-2 font-semibold text-pri"
            >
              {t(row.pivot_log_id !== null ? "costs.openInPivotLogs" : "costs.openInJournal")}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
