import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { asNumber, formatMediumDate } from "../weather/format"
import { LoadError, SourceTag, cardClass } from "../weather/ui"
import { addDays, isWeekend, sundayOf } from "../../lib/weeks"
import { attendanceKey, type AttendanceItem, type PersonAttendance } from "./attendance"
import { MonthPicker, StatusTag, TotalsLine } from "./attendanceUi"

type WeekGroup = { sunday: string; days: AttendanceItem[]; atWork: number; hours: number }

/** Days grouped by farm week, Sunday to Saturday (urgent fix 5), with each week's totals. */
function byWeek(days: AttendanceItem[]): WeekGroup[] {
  const groups: WeekGroup[] = []
  for (const day of days) {
    const sunday = sundayOf(day.date)
    let group = groups.find((item) => item.sunday === sunday)
    if (group === undefined) {
      group = { sunday, days: [], atWork: 0, hours: 0 }
      groups.push(group)
    }
    group.days.push(day)
    if (day.status === "present") group.atWork += 1
    if (day.status === "half_day") group.atWork += 0.5
    group.hours += asNumber(day.hours) ?? 0
  }
  return groups
}

/** One person's attendance, month by month: totals and the days behind them. */
export function PersonAttendanceCard({ farmId, workerId }: { farmId: string; workerId: string }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  // null = the farm's current month, which the API knows.
  const [month, setMonth] = useState<string | null>(null)
  const load = (chosen: string | null) => ({
    queryKey: [...attendanceKey(farmId), "person", workerId, chosen],
    queryFn: () =>
      apiGet<PersonAttendance>(
        `/v1/farms/${farmId}/people/${workerId}/attendance${chosen === null ? "" : `?month=${chosen}`}`,
      ),
  })
  const latest = useQuery(load(null))
  const query = useQuery(load(month))
  const data = query.data
  return (
    <section className={cardClass}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-[15px] font-bold">{t("team.attendance.historyTitle")}</h2>
          <SourceTag kind="calculated" />
        </div>
        {latest.data !== undefined ? (
          <MonthPicker
            month={month ?? latest.data.month}
            last={latest.data.month}
            onChange={(next) => setMonth(next === latest.data.month ? null : next)}
          />
        ) : null}
      </div>
      <p className="mt-2 text-[12px] text-mut">{t("team.attendance.costNote")}</p>
      {query.isError ? (
        <LoadError onRetry={() => void query.refetch()} />
      ) : data === undefined ? (
        <div className="mt-3 h-24 animate-pulse rounded-xl bg-[#E5E7EB]" />
      ) : data.days.length === 0 ? (
        <p className="py-6 text-center text-[13px] text-mut">{t("team.attendance.noDays")}</p>
      ) : (
        <>
          <TotalsLine totals={data.totals} labourCounted={data.labour_counted} />
          <div className="mt-3 flex flex-col gap-3">
            {byWeek(data.days).map((week) => (
              <section key={week.sunday}>
                <p className="flex flex-wrap items-baseline justify-between gap-2 rounded-lg bg-[#F7F8F7] px-2 py-1.5 text-[12px]">
                  <span className="font-semibold">
                    {t("team.attendance.weekOf", {
                      from: formatMediumDate(week.sunday, lang),
                      to: formatMediumDate(addDays(week.sunday, 6), lang),
                    })}
                  </span>
                  <bdi className="text-mut">
                    {t("team.attendance.weekTotals", {
                      days: formatNumber(week.atWork, 1, lang),
                      hours: formatNumber(week.hours, 2, lang),
                    })}
                  </bdi>
                </p>
                <ul className="flex flex-col">
                {week.days.map((day) => (
                  <li
                    key={day.date}
                    data-weekend={isWeekend(day.date) || undefined}
                    className={`flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-2 py-2 text-[13px] ${isWeekend(day.date) ? "bg-[#F4F6F2]" : ""}`}
                  >
                    <span className="min-w-28 font-semibold">{formatMediumDate(day.date, lang)}</span>
                    <StatusTag status={day.status} />
                    {day.late === true ? <StatusTag status="late" /> : null}
                    {day.left_early === true ? <StatusTag status="left_early" /> : null}
                    {day.arrival_time !== null ? (
                      <span>
                        {t("team.attendance.arrival")} <bdi>{day.arrival_time}</bdi>
                      </span>
                    ) : null}
                    {day.departure_time !== null ? (
                      <span>
                        {t("team.attendance.departure")} <bdi>{day.departure_time}</bdi>
                      </span>
                    ) : null}
                    {day.hours !== null ? (
                      <bdi className="font-semibold">
                        {formatNumber(asNumber(day.hours), 2, lang)} {UNIT_HOURS}
                      </bdi>
                    ) : null}
                    {day.note !== null ? <span className="w-full break-words text-mut">{day.note}</span> : null}
                  </li>
                ))}
                </ul>
              </section>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
