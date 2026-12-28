import { useQuery } from "@tanstack/react-query"
import { ClipboardCheck } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { attendanceKey } from "../team/attendance"

/** "Attendance for today not done": the API says when (after the workday starts, sheet not saved). */
export function AttendanceDueCard({ farmId }: { farmId: string }) {
  const { t } = useTranslation()
  const { access } = useAuth()
  const query = useQuery({
    queryKey: [...attendanceKey(farmId), "today"],
    queryFn: () => apiGet<{ date: string; due: boolean }>(`/v1/farms/${farmId}/attendance/today`),
    enabled: !access.read_only && (access.kind === "owner" || access.actions.includes("set_attendance")),
    refetchInterval: 5 * 60 * 1000,
  })
  // A reminder only: while loading, or when it cannot load, Today stays as it is.
  if (query.data?.due !== true) return null
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FDE68A] bg-[#FEF3C7] p-4">
      <div className="flex min-w-0 items-center gap-3">
        <ClipboardCheck className="size-5 shrink-0 text-amb" aria-hidden="true" />
        <div className="min-w-0">
          <h2 className="text-[15px] font-bold">{t("today.attendanceDue")}</h2>
          <p className="text-[13px] text-mut">{t("today.attendanceDueSub")}</p>
        </div>
      </div>
      <Link
        to="/team?tab=attendance"
        className="inline-flex min-h-11 items-center rounded-full bg-pri px-4 text-[13px] font-semibold text-white"
      >
        {t("today.attendanceFill")}
      </Link>
    </section>
  )
}
