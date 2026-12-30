import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useNavigate, useParams } from "react-router"
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useAuth } from "../../app/auth"
import { Drawer } from "../../components/Drawer"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { activeLang, type BlockDetail } from "../blocks/types"
import { asNumber, formatAxisDate, formatMediumDate } from "../weather/format"
import {
  FieldError,
  FieldLabel,
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { TrapForm } from "./TrapForm"
import { STATUS_PILL, type TrapDetail } from "./types"
import { sendOrKeep } from "../../lib/outbox"
import { DateInput } from "../../components/DateInput"

function Tile({ label, value, foot }: { label: string; value: string; foot?: string }) {
  return (
    <div className="rounded-xl bg-[#F7F8F7] p-3">
      <p className="text-[12px] text-mut">{label}</p>
      <p className="mt-1 text-[20px] font-bold" dir="ltr">{value}</p>
      {foot !== undefined ? <p className="text-[12px] text-mut">{foot}</p> : null}
    </div>
  )
}

export function TrapPage() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { blockId = "", trapId = "" } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const [editing, setEditing] = useState(false)
  const [day, setDay] = useState("")
  const [count, setCount] = useState("")
  const [note, setNote] = useState("")
  const [error, setError] = useState<string | undefined>()
  const [saving, setSaving] = useState(false)
  const [taskNote, setTaskNote] = useState<string | undefined>()

  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== "",
  })
  const key = ["trap", blockId, trapId]
  const trapQuery = useQuery({
    queryKey: key,
    queryFn: () => apiGet<TrapDetail>(`/v1/blocks/${blockId}/traps/${trapId}`),
    enabled: blockId !== "" && trapId !== "",
  })

  if (blockQuery.isPending || trapQuery.isPending) return <PageSkeleton />
  if (blockQuery.isError || trapQuery.isError) {
    return (
      <LoadError
        onRetry={() => {
          void blockQuery.refetch()
          void trapQuery.refetch()
        }}
      />
    )
  }
  const block = blockQuery.data
  const { trap, days, counts, today } = trapQuery.data
  const threshold = asNumber(trap.threshold)
  const fmt = (value: number | null, digits = 1) => (value === null ? "—" : formatNumber(value, digits, lang))
  const chart = days.map((item) => ({ label: formatAxisDate(item.day, lang), count: item.count }))
  const refresh = (saved?: TrapDetail) => {
    if (saved !== undefined) queryClient.setQueryData(key, saved)
    void queryClient.invalidateQueries({ queryKey: ["traps", blockId] })
    void queryClient.invalidateQueries({ queryKey: ["alerts"] })
  }

  async function saveCount() {
    const value = Number(count)
    if (count.trim() === "" || !Number.isInteger(value) || value < 0) {
      setError("pests.errors.count")
      return
    }
    setSaving(true)
    setError(undefined)
    try {
      const result = await sendOrKeep<TrapDetail>({
        method: "POST",
        url: `/v1/blocks/${blockId}/traps/${trapId}/counts`,
        body: {
          observed_on: day === "" ? today : day,
          count: value,
          notes: note.trim() === "" ? null : note.trim(),
        },
        label: `${trap.name} · ${value}`,
      })
      if (result.queued) setTaskNote("pests.keptOffline")
      else refresh(result.data)
      setCount("")
      setNote("")
    } catch (err: unknown) {
      const field = err instanceof ApiError ? Object.values(err.fields ?? {})[0] : undefined
      setError(typeof field === "string" ? field : "pests.errors.save")
    } finally {
      setSaving(false)
    }
  }

  async function removeCount(countId: string) {
    await apiSend("DELETE", `/v1/blocks/${blockId}/traps/${trapId}/counts/${countId}`)
    void trapQuery.refetch()
    refresh()
  }

  async function scoutingTask() {
    if (currentFarmId === null) return
    try {
      await apiSend("POST", `/v1/farms/${currentFarmId}/tasks`, {
        title: t("pests.scoutingTitle", { pest: trap.pest, trap: trap.name }),
        notes: null,
        block_id: blockId,
        worker_id: null,
        due_on: today,
      })
      setTaskNote("pests.taskCreated")
    } catch {
      setTaskNote("pests.errors.save")
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={`${block.name} › ${t("pests.title")}`}
        title={trap.name}
        sub={`${trap.pest} · ${t(`pests.kinds.${trap.kind}`)}`}
        actions={
          <>
            <Link to={`/blocks/${blockId}/pests`} className={`inline-flex items-center ${outlineBtn}`}>
              {t("pests.back")}
            </Link>
            <button type="button" className={outlineBtn} onClick={() => setEditing(true)}>
              {t("pests.edit")}
            </button>
            <button type="button" className={outlineBtn} onClick={() => void scoutingTask()}>
              {t("pests.scoutingTask")}
            </button>
            <Link
              to={`/blocks/${blockId}/journal?new=crop_protection_spray`}
              className={`inline-flex items-center ${primaryBtn}`}
            >
              {t("pests.registerTreatment")}
            </Link>
          </>
        }
      />
      {taskNote !== undefined ? (
        <p className="rounded-xl bg-[#D8F3DC] px-4 py-2 text-[13px] font-semibold text-pri">
          {t(taskNote)} {taskNote === "pests.taskCreated" ? <Link to="/team" className="underline">{t("pests.openTeam")}</Link> : null}
        </p>
      ) : null}
      <div className="grid grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] gap-4">
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">{t("pests.recordCount")}</h2>
          <form
            className="grid grid-cols-2 gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              void saveCount()
            }}
          >
            <div>
              <FieldLabel label={t("pests.fields.date")} />
              <DateInput className={fieldClass} max={today} value={day || today} onChange={(e) => setDay(e.target.value)} />
            </div>
            <div>
              <FieldLabel label={t("pests.fields.count")} tag="required" />
              <input className={fieldClass} inputMode="numeric" dir="ltr" value={count} onChange={(e) => setCount(e.target.value)} />
            </div>
            <div className="col-span-2">
              <FieldLabel label={t("pests.fields.notes")} tag="optional" />
              <input className={fieldClass} value={note} onChange={(e) => setNote(e.target.value)} />
            </div>
            <div className="col-span-2 flex items-center justify-between gap-2">
              <p className="text-[12px] text-mut">{t("pests.countHint")}</p>
              <button type="submit" className={primaryBtn} disabled={saving}>
                {t("pests.saveCount")}
              </button>
            </div>
            <div className="col-span-2">
              <FieldError message={error} />
            </div>
          </form>
        </section>
        <div className="flex flex-col gap-4">
          <section className={cardClass}>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[15px] font-bold">{t("pests.count")}</h2>
              <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS_PILL[trap.status]}`}>
                {t(`pests.status.${trap.status}`)}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Tile label={t("pests.cols.countToday")} value={trap.count_today === null ? "—" : String(trap.count_today)} />
              <Tile label={t("pests.cols.threshold")} value={fmt(threshold, 2)} foot={t("pests.thresholdYours")} />
              <Tile
                label={t("pests.cols.trend")}
                value={trap.trend_pct === null ? "—" : `${asNumber(trap.trend_pct)! > 0 ? "+" : ""}${fmt(asNumber(trap.trend_pct))} %`}
              />
              <Tile
                label={t("pests.daysAbove")}
                value={trap.days_above === null ? "—" : String(trap.days_above)}
                foot={t("pests.daysUnit")}
              />
            </div>
          </section>
          <section className={cardClass}>
            <h2 className="mb-2 text-[15px] font-bold">{t("pests.health")}</h2>
            <dl className="text-[13px]">
              {[
                [t("pests.lastCount"), trap.latest_on === null ? "—" : `${trap.latest_count} · ${formatMediumDate(trap.latest_on, lang)}`],
                [t("pests.fields.lure"), trap.lure_replaced_on === null ? "—" : formatMediumDate(trap.lure_replaced_on, lang)],
                [t("pests.fields.kind"), t(`pests.kinds.${trap.kind}`)],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between border-b border-line py-2 last:border-b-0">
                  <dt className="text-mut">{label}</dt>
                  <dd className="font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      </div>
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("pests.pressure14")}</h2>
        <p className="mb-3 text-[12px] text-mut">{t("pests.pressure14Sub")}</p>
        {days.every((item) => item.count === null) ? (
          <div className="flex h-[220px] items-center justify-center rounded-xl bg-[#F9FAFB] text-mut">
            {t("pests.noData")}
          </div>
        ) : (
          <div dir="ltr" className="h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chart} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#EEF0EE" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={36} />
                <Tooltip formatter={(value) => [String(value), t("pests.fields.count")]} />
                <Bar dataKey="count" fill="#1F4D3A" radius={[4, 4, 0, 0]} />
                {threshold !== null ? (
                  <ReferenceLine y={threshold} stroke="#DC2626" strokeDasharray="4 3" label={{ value: t("pests.cols.threshold"), fontSize: 11, fill: "#DC2626", position: "insideTopRight" }} />
                ) : null}
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
      <section className={cardClass}>
        <h2 className="mb-2 text-[15px] font-bold">{t("pests.history")}</h2>
        <table className="w-full text-[13px]">
          <thead className="text-[12px] uppercase tracking-wide text-mut">
            <tr className="border-b border-line">
              <th className="py-2 text-start">{t("pests.fields.date")}</th>
              <th className="py-2 text-start">{t("pests.fields.count")}</th>
              <th className="py-2 text-start">{t("pests.fields.notes")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {counts.length === 0 ? (
              <tr>
                <td colSpan={4} className="py-4 text-center font-semibold">{t("pests.noCounts")}</td>
              </tr>
            ) : (
              counts.map((row) => (
                <tr key={row.id} className="border-b border-line last:border-b-0">
                  <td className="py-2">{formatMediumDate(row.observed_on, lang)}</td>
                  <td className="py-2" dir="ltr">{row.count}</td>
                  <td className="py-2 text-mut">{row.notes ?? ""}</td>
                  <td className="py-2 text-end">
                    <button type="button" className="text-[12px] font-semibold text-red" onClick={() => void removeCount(row.id)}>
                      {t("pests.deleteCount")}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
      <Drawer open={editing} onOpenChange={setEditing} crumb={t("pests.title")} title={trap.name}>
        {editing ? (
          <TrapForm
            blockId={blockId}
            blockName={block.name}
            outline={block.outline}
            trap={trap}
            onSaved={(saved) => refresh(saved)}
            onDeleted={() => {
              refresh()
              void navigate(`/blocks/${blockId}/pests`)
            }}
            onClose={() => setEditing(false)}
          />
        ) : null}
      </Drawer>
    </div>
  )
}
