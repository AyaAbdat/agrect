import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { apiGet } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { asNumber, formatMediumDate } from "../weather/format"
import { LoadError, SourceTag, cardClass } from "../weather/ui"
import { attendanceKey, type PersonAttendance } from "./attendance"
import { MonthPicker, StatusTag, TotalsLine } from "./attendanceUi"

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
          <ul className="mt-3 flex flex-col">
            {data.days.map((day) => (
              <li
                key={day.date}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line py-2 text-[13px]"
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
        </>
      )}
    </section>
  )
}
