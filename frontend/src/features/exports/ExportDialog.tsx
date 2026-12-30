import { useQuery } from "@tanstack/react-query"
import { useCallback, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Modal } from "../../components/Modal"
import { canSee } from "../../lib/access"
import { ApiError, apiDownload, apiGet, apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import { FormError, inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { ExportResult, type MadeFile } from "./ExportResult"
import { exportErrorKey } from "./errors"
import {
  TEMPLATES,
  type ExportFormat,
  type ExportLanguage,
  type ExportRequest,
  type ExportTemplate,
  type PrintData,
} from "./types"
import { DateInput } from "../../components/DateInput"

const FORM_ID = "export-form"
const PERIODS = ["week", "month", "season", "custom"] as const
type PeriodChoice = (typeof PERIODS)[number]
const FORMATS: ExportFormat[] = ["xlsx", "docx", "pdf"]
const LANGUAGES: ExportLanguage[] = ["fr", "ar", "en"]

function isoDay(day: Date): string {
  const two = (value: number) => String(value).padStart(2, "0")
  return `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}`
}

/** The last 7 days, the last month or the calendar-year season, up to today. */
function periodDates(choice: Exclude<PeriodChoice, "custom">): { from: string; to: string } {
  const today = new Date()
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  if (choice === "week") start.setDate(start.getDate() - 6)
  else if (choice === "month") {
    const day = start.getDate()
    start.setDate(1)
    start.setMonth(start.getMonth() - 1)
    // 31 March: the last day of February, not 3 March.
    start.setDate(Math.min(day, new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate()))
    start.setDate(start.getDate() + 1)
  } else start.setMonth(0, 1)
  return { from: isoDay(start), to: isoDay(today) }
}

function Chip({ selected, onClick, children }: { selected: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold ${
        selected ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white"
      }`}
    >
      {children}
    </button>
  )
}

/** Everyone or everything by default; ticking some keeps only those. */
function ChoiceList({
  legend,
  all,
  options,
  chosen,
  onChange,
}: {
  legend: string
  all: string
  options: { id: string; name: string }[]
  chosen: string[]
  onChange: (ids: string[]) => void
}) {
  if (options.length === 0) return null
  return (
    <fieldset>
      <legend className="mb-1.5 text-[13px] font-semibold">{legend}</legend>
      <div className="max-h-44 overflow-y-auto rounded-xl border border-line px-3">
        <label className="flex min-h-11 items-center gap-3 border-b border-line text-[14px]">
          <input
            type="checkbox"
            className="size-5 accent-pri"
            checked={chosen.length === 0}
            onChange={() => onChange([])}
          />
          {all}
        </label>
        {options.map((row) => (
          <label key={row.id} className="flex min-h-11 items-center gap-3 text-[14px]">
            <input
              type="checkbox"
              className="size-5 accent-pri"
              checked={chosen.includes(row.id)}
              onChange={(change) =>
                onChange(change.target.checked ? [...chosen, row.id] : chosen.filter((id) => id !== row.id))
              }
            />
            <span dir="auto">{row.name}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** Template, period, blocks, staff, language and format; then the file with ways to share it. */
export function ExportDialog({
  farmId,
  template: first,
  blockId,
  personId,
  from: firstFrom,
  to: firstTo,
  onClose,
}: {
  farmId: string
  template: ExportTemplate
  blockId?: string
  personId?: string
  from?: string
  to?: string
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const { access } = useAuth()
  const [template, setTemplate] = useState(first)
  const given = firstFrom !== undefined && firstTo !== undefined
  const [period, setPeriod] = useState<PeriodChoice>(given ? "custom" : "month")
  const [dates, setDates] = useState(
    given ? { from: firstFrom, to: firstTo } : periodDates("month"),
  )
  const [blockIds, setBlockIds] = useState<string[]>(blockId === undefined ? [] : [blockId])
  const [workerIds, setWorkerIds] = useState<string[]>(personId === undefined ? [] : [personId])
  const [language, setLanguage] = useState(activeLang(i18n.resolvedLanguage ?? i18n.language) as ExportLanguage)
  const [format, setFormat] = useState<ExportFormat>("xlsx")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [made, setMade] = useState<{ request: ExportRequest; file: MadeFile } | null>(null)

  const allowed = TEMPLATES.filter((row) => canSee(access, row.part))
  const filters = TEMPLATES.find((row) => row.id === template)?.filter ?? []
  const byBlock = filters.includes("blocks") || filters.includes("pivots")
  const byPerson = filters.includes("people")
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: byBlock && canSee(access, "blocks_maps"),
  })
  const peopleQuery = useQuery({
    queryKey: ["workers", farmId],
    queryFn: () => apiGet<{ workers: { id: string; name: string }[] }>(`/v1/farms/${farmId}/workers`),
    enabled: byPerson && canSee(access, "team_tasks"),
  })
  const blocks = (blocksQuery.data ?? []).filter(
    (row) => row.status !== "archived" && (filters.includes("blocks") || row.irrigation_kind === "pivot"),
  )

  function choosePeriod(next: PeriodChoice) {
    setPeriod(next)
    if (next !== "custom") setDates(periodDates(next))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (dates.from === "" || dates.to === "" || dates.to < dates.from) {
      setError("exports.errors.dates")
      return
    }
    setError(null)
    setBusy(true)
    const request: ExportRequest = {
      template,
      format,
      language,
      ...dates,
      // Only what this template can filter on, and only what is still in the list.
      block_ids: byBlock ? blockIds.filter((id) => id === blockId || blocks.some((row) => row.id === id)) : [],
      worker_ids: byPerson ? workerIds : [],
    }
    const path = `/v1/farms/${farmId}/exports`
    try {
      if (format === "pdf") {
        const data = await apiSend<PrintData>("POST", path, request)
        setMade({ request, file: { name: data.file_name, blob: null } })
      } else {
        const { blob, fileName } = await apiDownload(path, request)
        setMade({ request, file: { name: fileName ?? `export.${format}`, blob } })
      }
    } catch (caught) {
      setError(exportErrorKey(caught instanceof ApiError ? caught : null))
    }
    setBusy(false)
  }

  const close = useCallback(() => onClose(), [onClose])

  return (
    <Modal
      open
      onClose={close}
      labelledBy="export-title"
      title={made === null ? t("exports.title") : t("exports.ready")}
      sub={made === null ? undefined : t(`exports.templates.${made.request.template}`)}
      footer={
        made === null ? (
          <>
            <button type="button" className={outlineButton} onClick={onClose}>
              {t("journal.cancel")}
            </button>
            <button type="submit" form={FORM_ID} className={primaryButton} disabled={busy}>
              {busy ? t("exports.making") : t("exports.make")}
            </button>
          </>
        ) : (
          <>
            <button type="button" className={outlineButton} onClick={() => setMade(null)}>
              {t("exports.change")}
            </button>
            <button type="button" className={outlineButton} onClick={onClose}>
              {t("drawer.close")}
            </button>
          </>
        )
      }
    >
      {made !== null ? (
        <ExportResult farmId={farmId} request={made.request} file={made.file} />
      ) : (
        <form id={FORM_ID} className="flex flex-col gap-4" onSubmit={(event) => void onSubmit(event)}>
          <label className="block">
            <span className="mb-1.5 block text-[13px] font-semibold">{t("exports.template")}</span>
            <select
              className={inputClass}
              value={template}
              onChange={(change) => setTemplate(change.target.value as ExportTemplate)}
            >
              {allowed.map((row) => (
                <option key={row.id} value={row.id}>
                  {t(`exports.templates.${row.id}`)}
                </option>
              ))}
            </select>
          </label>
          <fieldset>
            <legend className="mb-1.5 text-[13px] font-semibold">{t("exports.period")}</legend>
            <div className="flex flex-wrap gap-2">
              {PERIODS.map((row) => (
                <Chip key={row} selected={period === row} onClick={() => choosePeriod(row)}>
                  {t(`exports.periods.${row}`)}
                </Chip>
              ))}
            </div>
            <div className="mt-2 flex flex-wrap gap-3">
              {(["from", "to"] as const).map((side) => (
                <label key={side} className="min-w-36 flex-1">
                  <span className="mb-1 block text-[12px] text-mut">{t(`exports.${side}`)}</span>
                  <DateInput
                    dir="ltr"
                    lang="en"
                    className={inputClass}
                    value={dates[side]}
                    onChange={(change) => {
                      setPeriod("custom")
                      setDates({ ...dates, [side]: change.target.value })
                    }}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          {byBlock ? (
            <ChoiceList
              legend={t(filters.includes("pivots") ? "exports.pivots" : "exports.blocks")}
              all={t(
                access.all_blocks
                  ? filters.includes("pivots")
                    ? "exports.allPivots"
                    : "exports.allBlocks"
                  : "exports.myBlocks",
              )}
              options={blocks}
              chosen={blockIds}
              onChange={setBlockIds}
            />
          ) : null}
          {byPerson ? (
            <ChoiceList
              legend={t("exports.people")}
              all={t("exports.allPeople")}
              options={peopleQuery.data?.workers ?? []}
              chosen={workerIds}
              onChange={setWorkerIds}
            />
          ) : null}
          <fieldset>
            <legend className="mb-1.5 text-[13px] font-semibold">{t("exports.format")}</legend>
            <div className="flex flex-wrap gap-2">
              {FORMATS.map((row) => (
                <Chip key={row} selected={format === row} onClick={() => setFormat(row)}>
                  {t(`exports.formats.${row}`)}
                </Chip>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="mb-1.5 text-[13px] font-semibold">{t("exports.language")}</legend>
            <div className="flex flex-wrap gap-2">
              {LANGUAGES.map((row) => (
                <Chip key={row} selected={language === row} onClick={() => setLanguage(row)}>
                  {t(`exports.languages.${row}`)}
                </Chip>
              ))}
            </div>
          </fieldset>
          {error !== null ? <FormError message={error} /> : null}
        </form>
      )}
    </Modal>
  )
}
