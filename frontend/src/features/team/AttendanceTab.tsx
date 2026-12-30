import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { canAdd, canSee } from "../../lib/access"
import { apiGet } from "../../lib/api"
import { inputClass } from "../pivots/ui"
import type { FarmClock } from "../soilwater/types"
import { farmToday } from "../weather/format"
import { FieldError, LoadError, PageSkeleton, SourceTag, cardClass } from "../weather/ui"
import { attendanceKey, type AttendanceSheet, type AttendanceSummary, type WorkdayTimes } from "./attendance"
import { AttendanceSheetForm } from "./AttendanceSheetForm"
import { TotalsLine } from "./attendanceUi"
import { ExportButton } from "../exports/ExportButton"
import { DateInput } from "../../components/DateInput"

function WorkdayLine({ workday, mayChange }: { workday: WorkdayTimes; mayChange: boolean }) {
  const { t } = useTranslation()
  const set = (["workday_start", "workday_end", "late_after"] as const).filter(
    (field) => workday[field] !== null,
  )
  return (
    <div className="mt-1 text-[13px] text-mut sm:flex sm:items-center sm:gap-2">
      <p>
        {set.length === 0
          ? t("workday.notSet")
          : set.map((field, index) => (
              <span key={field}>
                {index > 0 ? " · " : ""}
                {t(`workday.${field}`)} <bdi className="font-semibold">{workday[field]}</bdi>
              </span>
            ))}
      </p>
      {mayChange ? (
        <Link
          to="/settings/farm-details#workday"
          className="inline-flex min-h-11 items-center font-semibold text-pri sm:min-h-0"
        >
          {t("workday.change")}
        </Link>
      ) : null}
    </div>
  )
}

export function AttendanceTab() {
  const { currentFarmId: farmId } = useAuth()
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  if (farmId === null) return null
  if (farmQuery.isPending) return <PageSkeleton />
  if (farmQuery.isError) return <LoadError onRetry={() => void farmQuery.refetch()} />
  return <AttendanceDays key={farmId} farmId={farmId} timezone={farmQuery.data.timezone} />
}

function AttendanceDays({ farmId, timezone }: { farmId: string; timezone: string }) {
  const { t } = useTranslation()
  const { access } = useAuth()
  const queryClient = useQueryClient()
  const today = farmToday(timezone)
  const [date, setDate] = useState(today)
  const [from, setFrom] = useState(`${today.slice(0, 8)}01`)
  const [to, setTo] = useState(today)
  const sheetKey = [...attendanceKey(farmId), "sheet", date]
  // Never from the cache: the form starts from the saved sheet and its version.
  const sheetQuery = useQuery({
    queryKey: sheetKey,
    queryFn: () => apiGet<AttendanceSheet>(`/v1/farms/${farmId}/attendance?date=${date}`),
    enabled: date !== "",
    gcTime: 0,
    refetchOnReconnect: false,
  })
  const rangeValid = from !== "" && to !== "" && to >= from
  const summaryQuery = useQuery({
    queryKey: [...attendanceKey(farmId), "summary", from, to],
    queryFn: () =>
      apiGet<AttendanceSummary>(`/v1/farms/${farmId}/attendance/summary?from=${from}&to=${to}`),
    enabled: rangeValid,
  })
  const summary = summaryQuery.data
  const dateClass = `${inputClass} sm:w-44`

  return (
    <div className="flex flex-col gap-4">
      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[15px] font-bold">{t("team.attendance.dailyTitle")}</h2>
            {sheetQuery.data !== undefined ? (
              <WorkdayLine
                workday={sheetQuery.data.workday}
                mayChange={canSee(access, "farm_settings") && canAdd(access, "farm_settings")}
              />
            ) : null}
          </div>
          <label className="flex w-full items-center gap-2 text-[13px] sm:w-auto">
            <span className="font-semibold text-mut">{t("team.attendance.date")}</span>
            <DateInput
              dir="ltr"
              lang="en"
              max={today}
              className={dateClass}
              value={date}
              onChange={(change) => setDate(change.target.value)}
            />
          </label>
        </div>
        {date === "" ? (
          <p className="py-8 text-center text-[13px] text-mut">{t("team.attendance.chooseDay")}</p>
        ) : sheetQuery.isError ? (
          <LoadError onRetry={() => void sheetQuery.refetch()} />
        ) : sheetQuery.data === undefined || sheetQuery.isFetching ? (
          <div className="mt-4 h-32 animate-pulse rounded-xl bg-[#E5E7EB]" />
        ) : (
          <AttendanceSheetForm
            key={`${date}:${sheetQuery.dataUpdatedAt}`}
            farmId={farmId}
            sheet={sheetQuery.data}
            timezone={timezone}
            mayEdit={canAdd(access, "team_tasks", "set_attendance")}
            onReload={() => void queryClient.invalidateQueries({ queryKey: sheetKey })}
          />
        )}
      </section>

      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-bold">{t("team.attendance.summaryTitle")}</h2>
            <SourceTag kind="calculated" />
          </div>
          <div className="grid w-full grid-cols-2 gap-2 text-[13px] sm:flex sm:w-auto sm:items-center">
            {(
              [
                ["from", from, setFrom],
                ["to", to, setTo],
              ] as const
            ).map(([name, value, set]) => (
              <label key={name} className="min-w-0 sm:flex sm:items-center sm:gap-2">
                <span className="font-semibold text-mut">{t(`team.attendance.${name}`)}</span>
                <DateInput
                  dir="ltr"
                  lang="en"
                  className={dateClass}
                  value={value}
                  onChange={(change) => set(change.target.value)}
                />
              </label>
            ))}
          </div>
        </div>
        {rangeValid ? (
          <div className="mt-3 flex justify-end">
            <ExportButton key={`${from}:${to}`} template="attendance" from={from} to={to} />
          </div>
        ) : null}
        <p className="mt-2 text-[12px] text-mut">{t("team.attendance.costNote")}</p>
        {!rangeValid ? (
          <FieldError message="team.errors.rangeInvalid" />
        ) : summaryQuery.isError ? (
          <LoadError onRetry={() => void summaryQuery.refetch()} />
        ) : summary === undefined ? (
          <div className="mt-4 h-28 animate-pulse rounded-xl bg-[#E5E7EB]" />
        ) : summary.workers.length === 0 ? (
          <p className="px-2 py-8 text-center text-[13px] text-mut">{t("team.attendance.summaryEmpty")}</p>
        ) : (
          <ul className="mt-3 flex flex-col">
            {summary.workers.map((row) => (
              <li key={row.worker_id} className="border-t border-line py-3">
                {canSee(access, "team_tasks") ? (
                  <Link
                    to={`/team/people/${row.worker_id}`}
                    className="inline-flex min-h-11 items-center text-[14px] font-semibold text-pri sm:min-h-0"
                  >
                    {row.worker_name}
                  </Link>
                ) : (
                  <p className="text-[14px] font-semibold">{row.worker_name}</p>
                )}
                <TotalsLine totals={row} labourCounted={summary.labour_counted} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
