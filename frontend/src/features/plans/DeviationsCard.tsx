import { useTranslation } from "react-i18next"
import { formatMediumDate } from "../weather/format"
import { cardClass, outlineBtn } from "../weather/ui"
import type { PlanDeviation } from "./types"

function formatDeviationDate(raw: string | null | undefined, lang: string): string {
  if (raw === null || raw === undefined || raw.trim() === "") return "—"
  const isoDay = raw.slice(0, 10)
  if (/^\d{4}-\d{2}-\d{2}$/.test(isoDay)) {
    return formatMediumDate(isoDay, lang)
  }
  return raw
}

function formatWhatChanged(
  item: PlanDeviation,
  t: (key: string) => string,
): string {
  const raw = item.what_changed ?? item.changed_fields
  if (typeof raw === "string" && raw.trim() !== "") return raw
  if (Array.isArray(raw) && raw.length > 0) {
    return raw
      .map((field) => {
        const key = `plans.deviations.fields.${field}`
        const translated = t(key)
        return translated === key ? field : translated
      })
      .join(", ")
  }
  return "—"
}

export function DeviationsCard({
  deviations,
  loading,
  error,
  onRetry,
  lang,
}: {
  deviations: PlanDeviation[]
  loading?: boolean
  error?: boolean
  onRetry?: () => void
  lang: string
}) {
  const { t } = useTranslation()

  return (
    <section className={cardClass}>
      <h2 className="text-[15px] font-bold">{t("plans.deviations.title")}</h2>

      {loading ? (
        <div className="mt-3 h-16 animate-pulse rounded-xl bg-[#E5E7EB]" />
      ) : error ? (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] text-red">
          <span>{t("common.loadError")}</span>
          {onRetry !== undefined ? (
            <button type="button" className={outlineBtn} onClick={onRetry}>
              {t("common.retry")}
            </button>
          ) : null}
        </div>
      ) : deviations.length === 0 ? (
        <p className="mt-3 py-6 text-center text-[13px] text-mut">
          {t("plans.deviations.empty")}
        </p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[600px] text-start text-[13px]">
            <thead className="text-[11px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start font-semibold">
                  {t("plans.deviations.colDate")}
                </th>
                <th className="py-2 pe-3 text-start font-semibold">
                  {t("plans.deviations.colWhatChanged")}
                </th>
                <th className="py-2 pe-3 text-start font-semibold">
                  {t("plans.deviations.colReason")}
                </th>
                <th className="py-2 text-start font-semibold">
                  {t("plans.deviations.colWho")}
                </th>
              </tr>
            </thead>
            <tbody>
              {deviations.map((item, index) => {
                const dateText = formatDeviationDate(item.date ?? item.changed_at, lang)
                const who = item.who ?? item.user_name ?? item.user_email ?? "—"
                return (
                  <tr
                    key={item.id ?? `${dateText}-${index}`}
                    className="border-b border-line last:border-b-0"
                  >
                    <td className="py-2.5 pe-3 align-top whitespace-nowrap font-medium">
                      {dateText}
                    </td>
                    <td className="py-2.5 pe-3 align-top">
                      {formatWhatChanged(item, t)}
                    </td>
                    <td className="py-2.5 pe-3 align-top text-mut">
                      {item.reason !== null && item.reason !== undefined && item.reason.trim() !== ""
                        ? item.reason
                        : "—"}
                    </td>
                    <td className="py-2.5 align-top text-mut">{who}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
