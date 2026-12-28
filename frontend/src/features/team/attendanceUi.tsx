import { ChevronLeft, ChevronRight } from "lucide-react"
import { useTranslation } from "react-i18next"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { shownMoney } from "../inventories/money"
import { asNumber } from "../weather/format"
import { formatMonth, shiftMonth, type AttendanceStatus, type AttendanceTotals } from "./attendance"

const STATUS_STYLE: Record<AttendanceStatus | "late" | "left_early", string> = {
  present: "bg-mint text-pri",
  half_day: "bg-mint text-pri",
  leave: "bg-[#E5E7EB] text-mut",
  absent: "bg-[#FEE2E2] text-red",
  late: "bg-[#FEF3C7] text-amb",
  left_early: "bg-[#FEF3C7] text-amb",
}

export function StatusTag({ status }: { status: AttendanceStatus | "late" | "left_early" }) {
  const { t } = useTranslation()
  return (
    <span
      className={`shrink-0 rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS_STYLE[status]}`}
    >
      {t(`team.attendance.status.${status}`)}
    </span>
  )
}

/** Days per status, hours and (when labour is counted) their cost, as labelled figures. */
export function TotalsLine({
  totals,
  labourCounted,
}: {
  totals: AttendanceTotals
  labourCounted: boolean
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const figures: [string, string][] = [
    ["present", formatNumber(totals.days_present, 0, lang)],
    ["half", formatNumber(totals.half_days, 0, lang)],
    ["leave", formatNumber(totals.leave_days, 0, lang)],
    ["absent", formatNumber(totals.absent_days, 0, lang)],
    ["late", formatNumber(totals.late_days, 0, lang)],
    ["early", formatNumber(totals.early_days, 0, lang)],
    ["hours", `${formatNumber(asNumber(totals.hours), 2, lang)} ${UNIT_HOURS}`],
  ]
  if (labourCounted) {
    const cost = shownMoney(totals, totals.labour_dzd, lang, t)
    figures.push(["labour", totals.labour_dzd === null ? cost : `${cost} ${t("common.dzd")}`])
  }
  return (
    <>
      <dl className="mt-2 flex flex-wrap gap-y-2">
        {figures.map(([name, value]) => (
          <div key={name} className="w-1/3 min-w-0 pe-2 sm:w-[12.5%]">
            <dt className="text-[12px] text-mut">{t(`team.attendance.totals.${name}`)}</dt>
            <dd className="text-[14px] font-semibold">
              <bdi>{value}</bdi>
            </dd>
          </div>
        ))}
      </dl>
      {totals.days_without_hours > 0 ? (
        <p className="mt-2 text-[12px] text-amb">
          {t("team.attendance.withoutHours", { n: totals.days_without_hours })}
        </p>
      ) : null}
      {labourCounted && totals.days_without_wage > 0 ? (
        <p className="mt-1 text-[12px] text-amb">
          {t("team.attendance.withoutWage", { n: totals.days_without_wage })}
        </p>
      ) : null}
    </>
  )
}

export function MonthPicker({
  month,
  last,
  onChange,
}: {
  month: string
  /** The current month: nothing is recorded after it. */
  last: string
  onChange: (month: string) => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const button =
    "flex size-11 items-center justify-center rounded-full border border-line bg-white disabled:opacity-40"
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        className={button}
        aria-label={t("team.attendance.previousMonth")}
        onClick={() => onChange(shiftMonth(month, -1))}
      >
        <ChevronLeft className="size-4 rtl:rotate-180" aria-hidden="true" />
      </button>
      <span className="min-w-32 text-center text-[14px] font-semibold">{formatMonth(month, lang)}</span>
      <button
        type="button"
        className={button}
        aria-label={t("team.attendance.nextMonth")}
        disabled={month >= last}
        onClick={() => onChange(shiftMonth(month, 1))}
      >
        <ChevronRight className="size-4 rtl:rotate-180" aria-hidden="true" />
      </button>
    </div>
  )
}
