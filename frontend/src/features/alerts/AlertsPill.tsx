import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { Badge } from "@/components/ui/badge"
import { activeLang } from "../blocks/types"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { highestSeverity } from "./format"
import type { AlertCount, AlertSeverity } from "./types"

const PILL_STYLES: Record<AlertSeverity, { button: string; badge: string }> = {
  critical: {
    button: "border-[#FECACA] bg-[#FEF2F2] text-red",
    badge: "bg-red text-white",
  },
  warning: {
    button: "border-[#FDE68A] bg-[#FFFBEB] text-amb",
    badge: "bg-amb text-white",
  },
  info: {
    button: "border-[#C7D2C9] bg-mint text-pri",
    badge: "bg-pri text-white",
  },
}

const NEUTRAL_STYLE = {
  button: "border-line bg-white text-text",
  badge: "bg-[#E5E7EB] text-mut",
}

export function AlertsPill({
  farmId,
  onClick,
}: {
  farmId: string | null
  onClick: () => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)

  const countQuery = useQuery({
    queryKey: ["alerts", farmId, "count"],
    queryFn: () => apiGet<AlertCount>(`/v1/farms/${farmId}/alerts/count`),
    enabled: farmId !== null,
    refetchInterval: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
  })

  const data = countQuery.data
  const severity = highestSeverity(data)
  const style = severity === null ? NEUTRAL_STYLE : PILL_STYLES[severity]
  const countLabel =
    data !== undefined && data.total > 0
      ? formatNumber(data.total, 0, lang)
      : t("common.missing")

  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex h-9 shrink-0 items-center gap-2 rounded-full border px-3.5 text-[12px] font-semibold ${style.button}`}
    >
      {t("top.alerts")}
      <Badge variant="secondary" className={style.badge} dir="ltr">
        {countLabel}
      </Badge>
    </button>
  )
}
