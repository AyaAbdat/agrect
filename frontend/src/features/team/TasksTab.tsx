import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Drawer } from "../../components/Drawer"
import { apiGet, apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import { formatMediumDate } from "../weather/format"
import {
  ChoiceChip,
  FieldError,
  FieldLabel,
  LoadError,
  PageSkeleton,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { DoneByField, doneByText } from "./DoneByField"
import { FinishTaskModal, JobFields, JobSummary, jobBody, jobDraft, type Job } from "./JobFields"
import { teamErrorState } from "./errors"
import type { DoneBy, WorkerList } from "./types"
import { DateInput } from "../../components/DateInput"

type Status = "todo" | "doing" | "done"
type Task = {
  id: string
  title: string
  notes: string | null
  block_id: string | null
  block_name: string | null
  worker_id: string | null
  worker_name: string | null
  due_on: string | null
  overdue: boolean
  status: Status
  version: number
  done_by: DoneBy | null
  job: Job | null
}

const COLUMNS: Status[] = ["todo", "doing", "done"]

function TaskForm({
  farmId,
  task,
  blocks,
  workers,
  onClose,
  onSaved,
}: {
  farmId: string
  task: Task | null
  blocks: BlockListItem[]
  workers: WorkerList["workers"]
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const [title, setTitle] = useState(task?.title ?? "")
  const [notes, setNotes] = useState(task?.notes ?? "")
  const [blockId, setBlockId] = useState(task?.block_id ?? "")
  const [workerId, setWorkerId] = useState(task?.worker_id ?? "")
  const [due, setDue] = useState(task?.due_on ?? "")
  const [doneBy, setDoneBy] = useState<string | null>(task?.done_by?.worker_id ?? null)
  const isDone = task?.status === "done"
  const [job, setJob] = useState(() => jobDraft(task?.job))
  const [jobErrors, setJobErrors] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | undefined>()
  const [saving, setSaving] = useState(false)

  async function submit() {
    if (title.trim() === "") {
      setError("tasks.errors.titleRequired")
      return
    }
    const jobPart = jobBody(job)
    if (isDone) {
      setJobErrors(jobPart.errors)
      if (Object.keys(jobPart.errors).length > 0) return
    }
    setSaving(true)
    setError(undefined)
    const body = {
      title: title.trim(),
      notes: notes.trim() === "" ? null : notes.trim(),
      block_id: blockId === "" ? null : blockId,
      worker_id: workerId === "" ? null : workerId,
      due_on: due === "" ? null : due,
      ...(isDone ? { done_by_worker_id: doneBy, ...jobPart.body } : {}),
    }
    try {
      if (task === null) {
        await apiSend("POST", `/v1/farms/${farmId}/tasks`, body)
      } else {
        await apiSend("PATCH", `/v1/farms/${farmId}/tasks/${task.id}`, body, {
          "If-Match": String(task.version),
        })
      }
      onSaved()
      onClose()
    } catch (err: unknown) {
      const parsed = teamErrorState(err)
      setJobErrors(parsed.fields)
      setError(parsed.fields.title ?? parsed.form ?? undefined)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault()
        void submit()
      }}
    >
      {isDone ? (
        <>
          <DoneByField value={doneBy} onChange={setDoneBy} />
          <JobFields farmId={farmId} draft={job} onChange={setJob} errors={jobErrors} />
        </>
      ) : null}
      <label className="block">
        <FieldLabel label={t("tasks.fields.title")} tag="required" />
        <input className={fieldClass} value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label className="block">
        <FieldLabel label={t("tasks.fields.notes")} tag="optional" />
        <textarea
          className={`${fieldClass} min-h-[80px] py-2`}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </label>
      <div className="grid grid-cols-2 gap-2.5">
        <label className="block">
          <FieldLabel label={t("tasks.fields.block")} tag="optional" />
          <select className={fieldClass} value={blockId} onChange={(e) => setBlockId(e.target.value)}>
            <option value="">{t("tasks.allBlocks")}</option>
            {blocks.map((block) => (
              <option key={block.id} value={block.id}>
                {block.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <FieldLabel label={t("tasks.fields.person")} tag="optional" />
          <select className={fieldClass} value={workerId} onChange={(e) => setWorkerId(e.target.value)}>
            <option value="">{t("tasks.everyone")}</option>
            {workers.map((worker) => (
              <option key={worker.id} value={worker.id}>
                {worker.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label className="block">
        <FieldLabel label={t("tasks.fields.due")} tag="optional" />
        <DateInput dir="ltr" className={fieldClass} value={due} onChange={(e) => setDue(e.target.value)} />
      </label>
      <FieldError message={error} />
      <div className="flex justify-end gap-2">
        <button type="button" className={outlineBtn} onClick={onClose}>
          {t("plans.cancel")}
        </button>
        <button type="submit" className={primaryBtn} disabled={saving}>
          {saving ? t("plans.saving") : t("plans.save")}
        </button>
      </div>
    </form>
  )
}

export function TasksTab() {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const queryClient = useQueryClient()
  const [view, setView] = useState<"board" | "list">("board")
  const [blockFilter, setBlockFilter] = useState("")
  const [personFilter, setPersonFilter] = useState("")
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Task | null>(null)
  const [finishing, setFinishing] = useState<Task | null>(null)
  const [moveError, setMoveError] = useState<string | null>(null)

  const params = new URLSearchParams()
  if (blockFilter !== "") params.set("block_id", blockFilter)
  if (personFilter !== "") params.set("worker_id", personFilter)
  const query = params.toString()

  const tasksQuery = useQuery({
    queryKey: ["tasks", farmId, query],
    queryFn: () => apiGet<{ tasks: Task[] }>(`/v1/farms/${farmId}/tasks${query ? `?${query}` : ""}`),
    enabled: farmId !== "",
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== "",
  })
  const workersQuery = useQuery({
    queryKey: ["workers", farmId],
    queryFn: () => apiGet<WorkerList>(`/v1/farms/${farmId}/workers`),
    enabled: farmId !== "",
  })

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["tasks", farmId] })
    // A finished job moves the hour meter and the costs.
    for (const key of ["machines", "machine", "maintenance-due", "farm-costs", "block-costs"]) {
      void queryClient.invalidateQueries({ queryKey: [key] })
    }
  }

  async function move(task: Task, status: Status) {
    setMoveError(null)
    try {
      await apiSend("PATCH", `/v1/farms/${farmId}/tasks/${task.id}`, { status }, {
        "If-Match": String(task.version),
      })
    } catch {
      setMoveError("tasks.errors.conflict")
    }
    refresh()
  }

  async function remove(task: Task) {
    try {
      await apiSend("DELETE", `/v1/farms/${farmId}/tasks/${task.id}`, undefined, {
        "If-Match": String(task.version),
      })
    } finally {
      refresh()
    }
  }

  if (tasksQuery.isPending) return <PageSkeleton />
  if (tasksQuery.isError) return <LoadError onRetry={refresh} />
  const tasks = tasksQuery.data.tasks

  const card = (task: Task) => (
    <div key={task.id} className="rounded-xl border border-line bg-white p-3 text-[13px]">
      <button
        type="button"
        className="text-start font-semibold hover:underline"
        onClick={() => {
          setEditing(task)
          setDrawerOpen(true)
        }}
      >
        {task.title}
      </button>
      <p className="mt-1 text-[12px] text-mut">
        {[task.block_name, task.worker_name].filter((v) => v !== null).join(" · ") || t("tasks.everyone")}
      </p>
      {task.due_on !== null ? (
        <p className={`mt-1 text-[12px] ${task.overdue ? "font-semibold text-red" : "text-mut"}`}>
          {t("tasks.due", { date: formatMediumDate(task.due_on, lang) })}
        </p>
      ) : null}
      {task.status === "done" && doneByText(task.done_by, t) !== null ? (
        <p className="mt-1 text-[12px] text-mut">
          {t("access.doneByText", { name: doneByText(task.done_by, t) })}
        </p>
      ) : null}
      {task.job !== null ? <JobSummary job={task.job} /> : null}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {COLUMNS.filter((status) => status !== task.status).map((status) => (
          <button
            key={status}
            type="button"
            className="min-h-11 rounded-full border border-line px-3 text-[12px] font-semibold text-pri sm:min-h-8"
            onClick={() => (status === "done" ? setFinishing(task) : void move(task, status))}
          >
            {t(`tasks.moveTo.${status}`)}
          </button>
        ))}
        <button
          type="button"
          className="ms-auto min-h-11 px-1 text-[12px] font-semibold text-red hover:underline sm:min-h-8"
          onClick={() => void remove(task)}
        >
          {t("people.delete")}
        </button>
      </div>
    </div>
  )

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex gap-2 pb-0.5">
          <ChoiceChip selected={view === "board"} onClick={() => setView("board")}>
            {t("tasks.board")}
          </ChoiceChip>
          <ChoiceChip selected={view === "list"} onClick={() => setView("list")}>
            {t("tasks.list")}
          </ChoiceChip>
        </div>
        <label className="block w-[200px]">
          <FieldLabel label={t("tasks.fields.block")} />
          <select className={fieldClass} value={blockFilter} onChange={(e) => setBlockFilter(e.target.value)}>
            <option value="">{t("tasks.allBlocks")}</option>
            {(blocksQuery.data ?? []).map((block) => (
              <option key={block.id} value={block.id}>
                {block.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block w-[200px]">
          <FieldLabel label={t("tasks.fields.person")} />
          <select className={fieldClass} value={personFilter} onChange={(e) => setPersonFilter(e.target.value)}>
            <option value="">{t("tasks.everyone")}</option>
            {(workersQuery.data?.workers ?? []).map((worker) => (
              <option key={worker.id} value={worker.id}>
                {worker.name}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className={`${primaryBtn} ms-auto`}
          onClick={() => {
            setEditing(null)
            setDrawerOpen(true)
          }}
        >
          {t("tasks.new")}
        </button>
      </div>
      {moveError !== null ? <p className="text-[12px] text-red">{t(moveError)}</p> : null}

      {view === "board" ? (
        <div className="grid grid-cols-3 gap-3">
          {COLUMNS.map((status) => {
            const column = tasks.filter((task) => task.status === status)
            return (
              <section key={status} className="min-h-[300px] rounded-2xl border border-line bg-[#F9FAFB] p-4">
                <h3 className="mb-3 text-[15px] font-bold">{t(`tasks.columns.${status}`)}</h3>
                <div className="flex flex-col gap-2">
                  {column.length === 0 ? (
                    <p className="text-[13px] text-mut">{t("tasks.none")}</p>
                  ) : (
                    column.map(card)
                  )}
                </div>
              </section>
            )
          })}
        </div>
      ) : (
        <section className="rounded-2xl border border-line bg-white p-4">
          {tasks.length === 0 ? (
            <p className="py-6 text-center text-[13px] text-mut">{t("tasks.none")}</p>
          ) : (
            <table className="w-full text-[13px]">
              <thead className="text-[12px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 pe-3 text-start">{t("tasks.fields.title")}</th>
                  <th className="py-2 pe-3 text-start">{t("tasks.fields.block")}</th>
                  <th className="py-2 pe-3 text-start">{t("tasks.fields.person")}</th>
                  <th className="py-2 pe-3 text-start">{t("tasks.fields.due")}</th>
                  <th className="py-2 text-start">{t("tasks.fields.status")}</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr key={task.id} className="border-b border-line last:border-b-0">
                    <td className="py-2.5 pe-3 font-semibold">{task.title}</td>
                    <td className="py-2.5 pe-3">{task.block_name ?? "—"}</td>
                    <td className="py-2.5 pe-3">{task.worker_name ?? "—"}</td>
                    <td className={`py-2.5 pe-3 ${task.overdue ? "font-semibold text-red" : ""}`}>
                      {task.due_on === null ? "—" : formatMediumDate(task.due_on, lang)}
                    </td>
                    <td className="py-2.5">{t(`tasks.columns.${task.status}`)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {finishing !== null ? (
        <FinishTaskModal
          key={finishing.id}
          farmId={farmId}
          task={finishing}
          onClose={() => setFinishing(null)}
          onSaved={refresh}
        />
      ) : null}
      <Drawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        crumb={t("team.title")}
        title={editing === null ? t("tasks.new") : t("tasks.edit")}
      >
        {drawerOpen ? (
          <TaskForm
            key={editing?.id ?? "new"}
            farmId={farmId}
            task={editing}
            blocks={blocksQuery.data ?? []}
            workers={workersQuery.data?.workers ?? []}
            onClose={() => setDrawerOpen(false)}
            onSaved={refresh}
          />
        ) : null}
      </Drawer>
    </div>
  )
}
