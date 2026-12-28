import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiGet, apiSend } from "../../lib/api"
import type { BlockListItem } from "../blocks/types"
import type { WorkerList } from "../team/types"
import { formatMediumDate } from "../weather/format"
import { FieldError, FieldLabel, LoadError, PageSkeleton, cardClass, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import { DeviationsCard } from "./DeviationsCard"
import { normalizeDeviations, type PlanDeviationsResponse } from "./types"
import { IfCanAdd } from "../../components/IfCanAdd"

type Protocol = {
  id: string
  job: string
  rules: string
  block_id: string | null
  signoffs: { worker_id: string; worker_name: string; signed_on: string }[]
  updated_at: string
  version: number
}

export function ProtocolsTab({
  farmId,
  block,
  lang,
}: {
  farmId: string
  block: BlockListItem | null
  lang: string
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const blockId = block?.id ?? null
  const [editing, setEditing] = useState<Protocol | null>(null)
  const [open, setOpen] = useState(false)
  const [job, setJob] = useState("")
  const [rules, setRules] = useState("")
  const [reason, setReason] = useState("")
  const [error, setError] = useState<string | undefined>()
  const [signFor, setSignFor] = useState<Record<string, string>>({})

  const listQuery = useQuery({
    queryKey: ["protocols", farmId, blockId],
    queryFn: () =>
      apiGet<{ protocols: Protocol[] }>(
        `/v1/farms/${farmId}/protocols${blockId === null ? "" : `?block_id=${blockId}`}`,
      ),
  })
  const deviationsQuery = useQuery({
    queryKey: ["protocol-deviations", farmId],
    queryFn: () => apiGet<PlanDeviationsResponse>(`/v1/farms/${farmId}/protocols/deviations`),
  })
  const workersQuery = useQuery({
    queryKey: ["workers", farmId],
    queryFn: () => apiGet<WorkerList>(`/v1/farms/${farmId}/workers`),
  })

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["protocols", farmId] })
    void queryClient.invalidateQueries({ queryKey: ["protocol-deviations", farmId] })
  }

  function openEditor(item: Protocol | null) {
    setEditing(item)
    setJob(item?.job ?? "")
    setRules(item?.rules ?? "")
    setReason("")
    setError(undefined)
    setOpen(true)
  }

  async function save() {
    if (job.trim() === "" || rules.trim() === "") {
      setError("plans.protocols.required")
      return
    }
    if (editing !== null && reason.trim() === "") {
      setError("plans.errors.reasonRequired")
      return
    }
    try {
      if (editing === null) {
        await apiSend("POST", `/v1/farms/${farmId}/protocols`, {
          job: job.trim(),
          rules: rules.trim(),
          block_id: blockId,
        })
      } else {
        await apiSend(
          "PATCH",
          `/v1/farms/${farmId}/protocols/${editing.id}`,
          { job: job.trim(), rules: rules.trim(), reason: reason.trim() },
          { "If-Match": String(editing.version) },
        )
      }
      setOpen(false)
      refresh()
    } catch {
      setError("plans.errors.save")
    }
  }

  async function sign(item: Protocol) {
    const workerId = signFor[item.id]
    if (workerId === undefined || workerId === "") return
    await apiSend("POST", `/v1/farms/${farmId}/protocols/${item.id}/signoffs`, { worker_id: workerId })
    refresh()
  }

  if (listQuery.isPending) return <PageSkeleton />
  if (listQuery.isError) return <LoadError onRetry={refresh} />
  const protocols = listQuery.data.protocols
  const workers = workersQuery.data?.workers ?? []

  return (
    <div className="flex flex-col gap-4">
      <section className={cardClass}>
        <div className="mb-3 flex items-start justify-between">
          <div>
            <h2 className="text-[16px] font-bold">{t("plans.protocols.title")}</h2>
            <p className="text-[13px] text-mut">{t("plans.protocols.sub")}</p>
          </div>
          <IfCanAdd part="records_compliance">
            <button type="button" className={primaryBtn} onClick={() => openEditor(null)}>
              {t("plans.protocols.new")}
            </button>
          </IfCanAdd>
        </div>
        {protocols.length === 0 ? (
          <p className="py-8 text-center text-[13px] font-semibold">{t("plans.protocols.empty")}</p>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start">{t("plans.protocols.job")}</th>
                <th className="py-2 pe-3 text-start">{t("plans.protocols.rules")}</th>
                <th className="py-2 pe-3 text-start">{t("plans.protocols.signedOff")}</th>
                <th className="py-2 text-start">{t("plans.protocols.updated")}</th>
              </tr>
            </thead>
            <tbody>
              {protocols.map((item) => (
                <tr key={item.id} className="border-b border-line align-top last:border-b-0">
                  <td className="py-2.5 pe-3">
                    <button type="button" className="font-semibold text-pri hover:underline" onClick={() => openEditor(item)}>
                      {item.job}
                    </button>
                  </td>
                  <td className="whitespace-pre-line py-2.5 pe-3">{item.rules}</td>
                  <td className="py-2.5 pe-3">
                    <p>{item.signoffs.length === 0 ? "—" : item.signoffs.map((s) => s.worker_name).join(", ")}</p>
                    <div className="mt-1 flex gap-1.5">
                      <select
                        className={`${fieldClass} h-8 w-[140px]`}
                        value={signFor[item.id] ?? ""}
                        onChange={(e) => setSignFor({ ...signFor, [item.id]: e.target.value })}
                      >
                        <option value="">{t("plans.protocols.person")}</option>
                        {workers.map((worker) => (
                          <option key={worker.id} value={worker.id}>
                            {worker.name}
                          </option>
                        ))}
                      </select>
                      <button type="button" className={`${outlineBtn} h-8`} onClick={() => void sign(item)}>
                        {t("plans.protocols.sign")}
                      </button>
                    </div>
                  </td>
                  <td className="py-2.5">{formatMediumDate(item.updated_at.slice(0, 10), lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <DeviationsCard
        deviations={normalizeDeviations(deviationsQuery.data)}
        loading={deviationsQuery.isPending}
        error={deviationsQuery.isError}
        onRetry={refresh}
        lang={lang}
      />
      <Drawer
        open={open}
        onOpenChange={setOpen}
        crumb={t("plans.protocols.title")}
        title={editing === null ? t("plans.protocols.new") : editing.job}
      >
        <div className="flex flex-col gap-4">
          <label className="block">
            <FieldLabel label={t("plans.protocols.job")} tag="required" />
            <input className={fieldClass} value={job} onChange={(e) => setJob(e.target.value)} />
          </label>
          <label className="block">
            <FieldLabel label={t("plans.protocols.rules")} tag="required" />
            <textarea className={`${fieldClass} min-h-[120px] py-2`} value={rules} onChange={(e) => setRules(e.target.value)} />
            {editing !== null ? <p className="mt-1 text-[12px] text-mut">{t("plans.protocols.rulesNote")}</p> : null}
          </label>
          {editing !== null ? (
            <label className="block">
              <FieldLabel label={t("plans.cropPlan.edit.reason")} tag="required" />
              <input className={fieldClass} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
          ) : null}
          <FieldError message={error} />
          <div className="flex justify-end gap-2">
            <button type="button" className={outlineBtn} onClick={() => setOpen(false)}>
              {t("plans.cancel")}
            </button>
            <button type="button" className={primaryBtn} onClick={() => void save()}>
              {t("plans.save")}
            </button>
          </div>
        </div>
      </Drawer>
    </div>
  )
}
