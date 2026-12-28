import { useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang } from "../blocks/types"
import { FormError, inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { asNumber, formatHour, formatMediumDate } from "../weather/format"
import {
  ATTENDANCE_STATUSES,
  attendanceErrors,
  attendanceKey,
  isConflict,
  type AttendanceItem,
  type AttendanceSheet,
  type AttendanceStatus,
} from "./attendance"
import { StatusTag } from "./attendanceUi"

type DraftRow = {
  worker_id: string
  name: string
  role: string | null
  hasApp: boolean
  /** null = not marked yet: the person is left out of the save. */
  status: AttendanceStatus | null
  /** "Late" was tapped: the arrival time is needed. */
  late: boolean
  arrival: string
  departure: string
  note: string
  open: boolean
  saved: AttendanceItem | undefined
}

const atWork = (status: AttendanceStatus | null) => status === "present" || status === "half_day"

function draftRows(sheet: AttendanceSheet): DraftRow[] {
  const saved = new Map(sheet.items.map((item) => [item.worker_id, item]))
  const row = (
    person: { worker_id: string; worker_name: string },
    role: string | null,
    hasApp: boolean,
  ): DraftRow => {
    const item = saved.get(person.worker_id)
    return {
      worker_id: person.worker_id,
      name: person.worker_name,
      role,
      hasApp,
      status: item?.status ?? null,
      late: item?.late === true,
      arrival: item?.arrival_time ?? "",
      departure: item?.departure_time ?? "",
      note: item?.note ?? "",
      open: Boolean(item?.arrival_time || item?.departure_time || item?.note),
      saved: item,
    }
  }
  const active = new Set(sheet.people.map((person) => person.worker_id))
  return [
    ...sheet.people.map((person) => row(person, person.role, person.has_app)),
    // Someone who has left since keeps their row on the days they were marked.
    ...sheet.items.filter((item) => !active.has(item.worker_id)).map((item) => row(item, null, true)),
  ]
}

function chipClass(selected: boolean, late = false): string {
  const on = late ? "border-amb bg-[#FEF3C7] text-amb" : "border-pri bg-pri text-white"
  return `inline-flex min-h-11 items-center rounded-full border px-3 text-[13px] font-semibold ${
    selected ? on : "border-[#C7D2C9] bg-white text-text"
  }`
}

/** The sheet of one day. Mount it again (new key) to start from freshly loaded data. */
export function AttendanceSheetForm({
  farmId,
  sheet,
  timezone,
  mayEdit,
  onReload,
}: {
  farmId: string
  sheet: AttendanceSheet
  timezone: string
  mayEdit: boolean
  onReload: () => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()
  const [current, setCurrent] = useState(sheet)
  const [rows, setRows] = useState(() => draftRows(sheet))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [conflict, setConflict] = useState(false)
  const [saving, setSaving] = useState(false)
  const [savedNotice, setSavedNotice] = useState(false)
  const lateAfter = current.workday.late_after
  const unmarked = rows.filter((row) => row.status === null).length

  function update(workerId: string, patch: Partial<DraftRow>) {
    setSavedNotice(false)
    setFormError(null)
    setErrors((now) =>
      Object.fromEntries(Object.entries(now).filter(([key]) => !key.startsWith(workerId))),
    )
    setRows((now) => now.map((row) => (row.worker_id === workerId ? { ...row, ...patch } : row)))
  }

  function mark(row: DraftRow, status: AttendanceStatus) {
    update(row.worker_id, {
      status,
      late: false,
      // Back from "Late", or not at work: the arrival no longer holds.
      arrival: atWork(status) && !row.late ? row.arrival : "",
      departure: atWork(status) ? row.departure : "",
    })
  }

  function markEveryone() {
    setSavedNotice(false)
    setFormError(null)
    setErrors({})
    setRows((now) =>
      now.map((row) =>
        row.status === "present" ? row : { ...row, status: "present", late: false, arrival: "", departure: "" },
      ),
    )
  }

  async function save() {
    const marked = rows.filter((row) => row.status !== null)
    const found: Record<string, string> = {}
    for (const row of marked) {
      if (row.late && row.arrival === "") {
        found[`${row.worker_id}.arrival_time`] = "team.attendance.errors.arrival"
      } else if (row.arrival !== "" && row.departure !== "" && row.departure <= row.arrival) {
        found[`${row.worker_id}.departure_time`] = "team.attendance.errors.departure"
      }
    }
    setErrors(found)
    setFormError(null)
    setConflict(false)
    if (Object.keys(found).length > 0) return setFormError("team.attendance.errors.check")
    if (marked.length === 0) return setFormError("team.attendance.errors.nobody")
    setSaving(true)
    try {
      const next = await apiSend<AttendanceSheet>(
        "PUT",
        `/v1/farms/${farmId}/attendance`,
        {
          date: current.date,
          items: marked.map((row) => ({
            worker_id: row.worker_id,
            status: row.status,
            arrival_time: row.arrival || null,
            departure_time: row.departure || null,
            note: row.note.trim() || null,
          })),
        },
        current.version === null ? undefined : { "If-Match": String(current.version) },
      )
      setCurrent(next)
      setRows(draftRows(next))
      setSavedNotice(true)
      void queryClient.invalidateQueries({
        queryKey: attendanceKey(farmId),
        predicate: (query) => query.queryKey[2] !== "sheet",
      })
    } catch (error) {
      const parsed = attendanceErrors(error)
      const byRow: Record<string, string> = {}
      let form = parsed.form
      for (const [field, message] of Object.entries(parsed.fields)) {
        const [, index, name] = field.split(".")
        const row = marked[Number(index)]
        if (row !== undefined && name !== undefined) byRow[`${row.worker_id}.${name}`] = message
        else form = message
      }
      setErrors(byRow)
      setFormError(form ?? "team.attendance.errors.check")
      setConflict(isConflict(error))
    } finally {
      setSaving(false)
    }
  }

  const stamp = (name: string | null, at: string | null) =>
    at === null
      ? null
      : {
          name: name ?? t("common.missing"),
          date: formatMediumDate(
            new Intl.DateTimeFormat("en-CA", { timeZone: timezone }).format(new Date(at)),
            lang,
          ),
          time: formatHour(at, timezone),
        }
  const filled = stamp(current.filled_by_name, current.filled_at)
  const edited = stamp(current.edited_by_name, current.edited_at)

  if (rows.length === 0) {
    return (
      <p className="px-2 py-10 text-center text-[13px] text-mut">
        {t("team.attendance.noActiveWorkers")}
      </p>
    )
  }
  return (
    <>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <div className="text-[13px] text-mut">
          {current.version === null ? <p>{t("team.attendance.notSaved")}</p> : null}
          {filled !== null ? <p>{t("team.attendance.filledBy", filled)}</p> : null}
          {edited !== null ? <p>{t("team.attendance.editedBy", edited)}</p> : null}
        </div>
        {mayEdit ? (
          <button type="button" className={outlineButton} onClick={markEveryone}>
            {t("team.attendance.everyone")}
          </button>
        ) : null}
      </div>

      <ul className="mt-3 flex flex-col">
        {rows.map((row) => {
          const arrivalError = errors[`${row.worker_id}.arrival_time`]
          const departureError = errors[`${row.worker_id}.departure_time`]
          const late = row.status === "present" && (row.late || row.saved?.late === true)
          const sameTimes =
            row.saved?.status === row.status &&
            (row.saved?.arrival_time ?? "") === row.arrival &&
            (row.saved?.departure_time ?? "") === row.departure
          const showTimes = atWork(row.status) && (row.open || row.late)
          return (
            <li key={row.worker_id} className="border-t border-line py-3">
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <div className="min-w-0">
                  <p className="text-[14px] font-semibold break-words">{row.name}</p>
                  <p className="text-[12px] text-mut">
                    {row.role === null ? t("team.attendance.left") : t(`team.roles.${row.role}`)}
                    {row.hasApp ? "" : ` · ${t("team.attendance.noApp")}`}
                  </p>
                </div>
                {mayEdit ? (
                  <div role="group" aria-label={row.name} className="flex flex-wrap gap-2">
                    {ATTENDANCE_STATUSES.map((status) => (
                      <button
                        key={status}
                        type="button"
                        aria-pressed={row.status === status && !row.late}
                        className={chipClass(row.status === status && !row.late)}
                        onClick={() => mark(row, status)}
                      >
                        {t(`team.attendance.status.${status}`)}
                      </button>
                    ))}
                    <button
                      type="button"
                      aria-pressed={row.late}
                      className={chipClass(row.late, true)}
                      onClick={() => update(row.worker_id, { status: "present", late: true, open: true })}
                    >
                      {t("team.attendance.status.late")}
                    </button>
                  </div>
                ) : row.status === null ? (
                  <span className="text-[13px] text-mut">{t("team.attendance.notMarked")}</span>
                ) : (
                  <span className="flex flex-wrap gap-2">
                    <StatusTag status={row.status} />
                    {late ? <StatusTag status="late" /> : null}
                    {row.saved?.left_early === true ? <StatusTag status="left_early" /> : null}
                  </span>
                )}
              </div>

              {mayEdit && row.status !== null && (row.open || row.late) ? (
                <div className="mt-2 flex flex-wrap gap-3">
                  {showTimes ? (
                    <>
                      <label className="block w-[calc(50%-0.375rem)] min-w-0 sm:w-36">
                        <span className="mb-1 block text-[12px] text-mut">{t("team.attendance.arrival")}</span>
                        <input
                          type="time"
                          dir="ltr"
                          className={inputClass}
                          value={row.arrival}
                          aria-invalid={arrivalError !== undefined}
                          onChange={(event) => update(row.worker_id, { arrival: event.target.value })}
                        />
                        <FormError message={arrivalError} />
                      </label>
                      <label className="block w-[calc(50%-0.375rem)] min-w-0 sm:w-36">
                        <span className="mb-1 block text-[12px] text-mut">{t("team.attendance.departure")}</span>
                        <input
                          type="time"
                          dir="ltr"
                          className={inputClass}
                          value={row.departure}
                          aria-invalid={departureError !== undefined}
                          onChange={(event) => update(row.worker_id, { departure: event.target.value })}
                        />
                        <FormError message={departureError} />
                      </label>
                    </>
                  ) : null}
                  <label className="block w-full min-w-0 sm:w-auto sm:flex-1">
                    <span className="mb-1 block text-[12px] text-mut">{t("team.attendance.note")}</span>
                    <input
                      className={inputClass}
                      maxLength={500}
                      value={row.note}
                      onChange={(event) => update(row.worker_id, { note: event.target.value })}
                    />
                  </label>
                </div>
              ) : null}
              {row.late && lateAfter === null ? (
                <p className="mt-1 text-[12px] text-amb">{t("team.attendance.lateNotSet")}</p>
              ) : row.late && row.arrival !== "" && lateAfter !== null && row.arrival <= lateAfter ? (
                <p className="mt-1 text-[12px] text-amb">
                  {t("team.attendance.notLate", { time: lateAfter })}
                </p>
              ) : null}

              <div className="flex flex-wrap items-center gap-x-3 text-[12px] text-mut">
                {!mayEdit && row.arrival !== "" ? (
                  <span>
                    {t("team.attendance.arrival")} <bdi>{row.arrival}</bdi>
                  </span>
                ) : null}
                {!mayEdit && row.departure !== "" ? (
                  <span>
                    {t("team.attendance.departure")} <bdi>{row.departure}</bdi>
                  </span>
                ) : null}
                {sameTimes && row.saved?.hours != null ? (
                  <span>
                    <bdi>
                      {formatNumber(asNumber(row.saved.hours), 2, lang)} {UNIT_HOURS}
                    </bdi>{" "}
                    · {t(`pivots.tags.${row.saved.source}`)}
                  </span>
                ) : null}
                {mayEdit && sameTimes && row.saved?.left_early === true ? (
                  <StatusTag status="left_early" />
                ) : null}
                {!mayEdit && row.note !== "" ? <span className="break-words">{row.note}</span> : null}
                {mayEdit && row.status !== null && !row.open && !row.late ? (
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center text-[13px] font-semibold text-pri"
                    onClick={() => update(row.worker_id, { open: true })}
                  >
                    {t(atWork(row.status) ? "team.attendance.addTimes" : "team.attendance.addNote")}
                  </button>
                ) : null}
              </div>
            </li>
          )
        })}
      </ul>

      {mayEdit ? (
        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-3">
          {unmarked > 0 ? (
            <span className="text-[13px] text-amb">{t("team.attendance.unmarked", { n: unmarked })}</span>
          ) : null}
          {savedNotice ? (
            <span role="status" className="text-[13px] font-semibold text-pri">
              {t("team.attendance.saved")}
            </span>
          ) : null}
          <FormError message={formError} />
          {conflict ? (
            <button type="button" className={outlineButton} onClick={onReload}>
              {t("team.attendance.reload")}
            </button>
          ) : null}
          <button type="button" className={primaryButton} disabled={saving} onClick={() => void save()}>
            {t(saving ? "team.attendance.saving" : "team.attendance.save")}
          </button>
        </div>
      ) : (
        <p className="border-t border-line pt-3 text-[12px] text-mut">{t("team.attendance.viewOnly")}</p>
      )}
    </>
  )
}
