import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { cn } from "@/lib/utils"
import { useAuth } from "../../app/auth"
import { UNIT_HA, UNIT_M } from "../../lib/units"
import { apiGet } from "../../lib/api"
import { canAdd, canSee } from "../../lib/access"
import { LoadError, SourceTag, outlineBtn } from "../weather/ui"
import { formatMediumDate } from "../weather/format"
import { borderKey, borderPath, formatArea, formatMetres, type FarmBorder } from "./border"

/** Settings › Farm details: the farm border's area and perimeter, with Edit (D-126). */
export function FarmBorderCard() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? i18n.language
  const { currentFarmId, access } = useAuth()
  const visible = canSee(access, "blocks_maps")
  const borderQuery = useQuery({
    queryKey: borderKey(currentFarmId),
    queryFn: () => apiGet<FarmBorder>(borderPath(currentFarmId ?? "")),
    enabled: currentFarmId !== null && visible,
  })
  if (!visible) return null
  const border = borderQuery.data
  const hasBorder = border !== undefined && border.area_ha !== null && border.perimeter_m !== null
  const mayEdit = canAdd(access, "farm_settings") && visible

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[16px] font-bold">{t("farmBorder.title")}</h2>
          <p className="mt-1 text-[13px] text-mut">{t("farmBorder.cardSub")}</p>
        </div>
        {mayEdit ? (
          <Link to="/settings/farm-border" className={cn(outlineBtn, "inline-flex h-11 shrink-0 items-center")}>
            {hasBorder ? t("farmBorder.edit") : t("farmBorder.draw")}
          </Link>
        ) : null}
      </div>
      {borderQuery.isPending ? (
        <div className="h-16 animate-pulse rounded-xl bg-[#F3F4F6]" />
      ) : borderQuery.isError ? (
        <LoadError onRetry={() => void borderQuery.refetch()} />
      ) : hasBorder ? (
        <>
          <dl className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-[#F9FAFB] p-3">
              <dt className="text-[12px] text-mut">{t("farmBorder.area")}</dt>
              <dd className="mt-1 text-[18px] font-bold" dir="ltr">
                {formatArea(border.area_ha ?? "0", lang)} {UNIT_HA}
              </dd>
            </div>
            <div className="rounded-xl bg-[#F9FAFB] p-3">
              <dt className="text-[12px] text-mut">{t("farmBorder.perimeter")}</dt>
              <dd className="mt-1 text-[18px] font-bold" dir="ltr">
                {formatMetres(border.perimeter_m ?? "0", lang)} {UNIT_M}
              </dd>
            </div>
          </dl>
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-mut">
            <SourceTag kind="calculated" />
            <span>{t("farmBorder.pointsCount", { count: border.points.length })}</span>
            {border.updated_at !== null ? (
              <span>
                ·{" "}
                {t("farmBorder.updated", {
                  date: formatMediumDate(border.updated_at.slice(0, 10), lang),
                  name: border.updated_by_name ?? "—",
                })}
              </span>
            ) : null}
          </div>
        </>
      ) : (
        <p className="rounded-xl bg-[#F9FAFB] px-4 py-5 text-center text-[13px] text-mut">
          {t("farmBorder.empty")}
        </p>
      )}
    </section>
  )
}
