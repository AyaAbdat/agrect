import { useTranslation } from "react-i18next"
import { UNIT_BAR, UNIT_L_S, UNIT_M } from "../../../lib/units"
import { usePivot } from "../../pivots/api"
import { useNumber } from "../../pivots/ui"
import { FactRow, InlineError } from "../wizard/wizardUi"

/** Sprinkler settings of a pivot block, shown where drip blocks show their layout (D-127). */
export function SprinklerFacts({ blockId }: { blockId: string }) {
  const { t } = useTranslation()
  const num = useNumber()
  const missing = t("common.missing")
  const pivotQuery = usePivot(blockId)
  if (pivotQuery.isPending) return <p className="mt-3 text-[13px]">{t("common.loading")}</p>
  if (pivotQuery.isError) return <InlineError onRetry={() => void pivotQuery.refetch()} />
  const pivot = pivotQuery.data
  if (pivot === null) return <p className="mt-3 text-[13px] text-mut">{t("pivots.errors.notSet")}</p>
  const unit = (value: string | null, places: number, name: string) =>
    value === null ? missing : `${num(value, places)} ${name}`
  return (
    <div className="mt-2">
      <FactRow label={t("pivots.fields.flow_l_s")} value={unit(pivot.flow_l_s, 1, UNIT_L_S)} />
      <FactRow label={t("pivots.fields.nozzle_count")} value={num(pivot.nozzle_count, 0)} />
      <FactRow label={t("pivots.fields.nozzle_type")} value={pivot.nozzle_type ?? missing} />
      <FactRow label={t("pivots.fields.pressure_bar")} value={unit(pivot.pressure_bar, 1, UNIT_BAR)} />
      <FactRow
        label={t("pivots.fields.end_gun")}
        value={t(`pivots.endGun.${pivot.end_gun === null ? "unknown" : pivot.end_gun ? "yes" : "no"}`)}
      />
      <FactRow label={t("pivots.fields.overhang_m")} value={unit(pivot.overhang_m, 1, UNIT_M)} />
    </div>
  )
}
