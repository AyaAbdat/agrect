import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router"
import { Drawer } from "../../components/Drawer"
import { activeLang } from "../blocks/types"
import { outlineBtn, primaryBtn } from "../weather/ui"
import type { JournalKind } from "./types"
import { DateInput } from "../../components/DateInput"
import { useQuery } from "@tanstack/react-query"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import type { BlockDetail } from "../blocks/types"
import { seasonBounds, seasonOf, startForCrop, useSeasonStarts, type SeasonStart } from "../seasons/seasons"

const KIND_OPTIONS: { kind: JournalKind; labelKey: string }[] = [
  { kind: "operation", labelKey: "journal.print.includeOperations" },
  { kind: "irrigation", labelKey: "journal.print.includeIrrigations" },
  { kind: "harvest", labelKey: "journal.print.includeHarvests" },
  { kind: "stage", labelKey: "journal.print.includeStages" },
  { kind: "capture", labelKey: "journal.print.includeCaptures" },
]

/** First day of the season today falls in for the block's crop (D-142). */
function seasonStart(today: string, start: SeasonStart): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(today)) return today
  return seasonBounds(seasonOf(today, start), start).from
}

function langLabelKey(lang: string): string {
  if (lang === "ar") return "journal.print.langAr"
  if (lang === "en") return "journal.print.langEn"
  return "journal.print.langFr"
}

function ExportJournalForm({
  blockId,
  today,
  onClose,
}: {
  blockId: string
  today: string
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId } = useAuth()
  const starts = useSeasonStarts(currentFarmId)
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
  })
  const start = startForCrop(starts.data, blockQuery.data?.crop?.id)
  const [picked, setFrom] = useState<string | null>(null)
  const from = picked ?? seasonStart(today, start)
  const [to, setTo] = useState(() => today)
  const [selected, setSelected] = useState<Record<JournalKind, boolean>>({
    operation: true,
    irrigation: true,
    harvest: true,
    stage: true,
    capture: true,
  })

  const chosenKinds = KIND_OPTIONS.filter((opt) => selected[opt.kind]).map((opt) => opt.kind)
  const invalidPeriod = from !== "" && to !== "" && from > to
  const canOpen = chosenKinds.length > 0 && !invalidPeriod

  function toggleKind(kind: JournalKind) {
    setSelected((prev) => ({ ...prev, [kind]: !prev[kind] }))
  }

  function openPrintView() {
    if (!canOpen) return
    const params = new URLSearchParams()
    if (from.trim() !== "") params.set("from", from.trim())
    if (to.trim() !== "") params.set("to", to.trim())
    params.set("types", chosenKinds.join(","))
    onClose()
    void navigate(`/blocks/${blockId}/journal/print?${params.toString()}`)
  }

  return (
    <div className="flex flex-col gap-5">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-[13px] font-semibold">
          {t("journal.print.period")}
        </legend>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1">
            <span className="text-[12px] text-mut">{t("journal.print.from")}</span>
            <DateInput
              dir="ltr"
              lang="en"
              className="h-9 rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[13px]"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[12px] text-mut">{t("journal.print.to")}</span>
            <DateInput
              dir="ltr"
              lang="en"
              className="h-9 rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[13px]"
              value={to}
              onChange={(e) => setTo(e.target.value)}
            />
          </label>
        </div>
        {invalidPeriod ? (
          <p className="text-[12px] text-red">{t("journal.print.invalidPeriod")}</p>
        ) : null}
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-[13px] font-semibold">
          {t("journal.print.include")}
        </legend>
        <div className="flex flex-col gap-2">
          {KIND_OPTIONS.map((opt) => (
            <label
              key={opt.kind}
              className="flex cursor-pointer items-center gap-2.5 text-[13px]"
            >
              <input
                type="checkbox"
                className="size-4 accent-pri"
                checked={selected[opt.kind]}
                onChange={() => toggleKind(opt.kind)}
              />
              <span>{t(opt.labelKey)}</span>
            </label>
          ))}
        </div>
        {chosenKinds.length === 0 ? (
          <p className="text-[12px] text-red">{t("journal.print.selectOneType")}</p>
        ) : null}
      </fieldset>

      <div className="flex items-center justify-between rounded-[10px] border border-line bg-bg px-3 py-2.5 text-[13px]">
        <span className="text-mut">{t("journal.print.language")}</span>
        <span className="font-semibold">{t(langLabelKey(lang))}</span>
      </div>

      <div className="flex items-center justify-end gap-2 pt-2">
        <button type="button" className={outlineBtn} onClick={onClose}>
          {t("journal.cancel")}
        </button>
        <button
          type="button"
          className={primaryBtn}
          disabled={!canOpen}
          onClick={openPrintView}
        >
          {t("journal.print.openPrintView")}
        </button>
      </div>
    </div>
  )
}

export function ExportJournalDrawer({
  open,
  onOpenChange,
  blockId,
  blockName,
  today,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  blockId: string
  blockName: string
  today: string
}) {
  const { t } = useTranslation()
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={blockName}
      title={t("journal.print.drawerTitle")}
    >
      {open ? (
        <ExportJournalForm
          blockId={blockId}
          today={today}
          onClose={() => onOpenChange(false)}
        />
      ) : null}
    </Drawer>
  )
}
