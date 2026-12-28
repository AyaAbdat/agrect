import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { IfCanAdd } from "../../components/IfCanAdd"
import { apiGet } from "../../lib/api"
import { canSee } from "../../lib/access"
import { crumbClass } from "../../lib/navStyles"
import { UNIT_BAR, UNIT_HA, UNIT_HOURS, UNIT_L, UNIT_L_S, UNIT_M, UNIT_MM, UNIT_MM_H, UNIT_PERCENT } from "../../lib/units"
import { cn } from "../../lib/utils"
import { formatHistoryDate } from "../blocks/display"
import type { BlockDetail } from "../blocks/types"
import { activeLang, cropLabel } from "../blocks/types"
import { integerKind } from "../blocks/wizard/numbers"
import type { MachineDetail } from "../team/types"
import { speedKey, pivotPath, usePivot, usePivotLogs, useUpkeep } from "./api"
import { UPKEEP_KINDS, UpkeepModal } from "./GensetUpkeep"
import { LogCard } from "./PivotLogsPage"
import { PivotLogSheet } from "./PivotLogSheet"
import type { Pivot, PivotSpeed, UpkeepKind } from "./types"
import {
  AddToCalibrationModal,
  HourMeterModal,
  Tag,
  cardClass,
  inputClass,
  outlineButton,
  primaryButton,
  useNumber,
  useHourMeter,
} from "./ui"

function Row({ label, value, tag }: { label: string; value: string; tag?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-line py-2 text-[13px] last:border-b-0">
      <span className="text-mut">{label}</span>
      <span className="flex items-center gap-2 text-end font-semibold">
        {tag}
        <span dir="auto">{value}</span>
      </span>
    </div>
  )
}

function CardTitle({ title, tag }: { title: string; tag?: React.ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-2">
      <h2 className="text-[15px] font-bold">{title}</h2>
      {tag}
    </div>
  )
}

/** Speed % -> hours per circle and pluviometry, labelled exactly as the API labels them. */
function SpeedCard({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t } = useTranslation()
  const num = useNumber()
  const [pctText, setPctText] = useState("")
  const [adding, setAdding] = useState(false)
  const pct = Number(pctText.trim())
  const valid = integerKind(pctText) === "ok" && pct >= 1 && pct <= 100
  const speedQuery = useQuery({
    queryKey: speedKey(blockId, pct),
    queryFn: () => apiGet<PivotSpeed>(`${pivotPath(blockId)}/speed?pct=${pct}`),
    enabled: valid,
  })
  const speed = valid ? speedQuery.data : undefined
  const canAddRow =
    speed !== undefined && speed.can_add_to_calibration && speed.hours_per_circle !== null
  return (
    <>
      <section className={cardClass}>
        <CardTitle title={t("pivots.calc.title")} tag={speed !== undefined ? <Tag kind={speed.label} /> : null} />
        <label className="block">
          <span className="mb-1.5 block text-[13px] font-semibold">{t("pivots.calc.speed")} ({UNIT_PERCENT})</span>
          <input
            className={inputClass}
            inputMode="numeric"
            value={pctText}
            placeholder={t("pivots.calc.placeholder")}
            onChange={(event) => setPctText(event.target.value)}
          />
        </label>
        {pctText.trim() !== "" && !valid ? (
          <p role="alert" className="mt-1 text-[12px] text-red">
            {t("pivots.errors.speedRange")}
          </p>
        ) : null}
        <div className="mt-2">
          <Row label={t("pivots.fields.default_direction")} value={t(`pivots.direction.${pivot.default_direction}`)} />
          <Row
            label={t("pivots.calc.hoursPerCircle")}
            value={speed?.hours_per_circle != null ? `${num(speed.hours_per_circle, 2)} ${UNIT_HOURS}` : t("common.missing")}
          />
        </div>
        {valid && speedQuery.isPending ? <p className="mt-2 text-[12px] text-mut">{t("common.loading")}</p> : null}
        {valid && speedQuery.isError ? (
          <button type="button" className="mt-2 min-h-11 text-[13px] text-pri underline" onClick={() => void speedQuery.refetch()}>
            {t("common.retry")}
          </button>
        ) : null}
        {speed?.label === "not_enough_data" ? (
          <p className="mt-2 text-[12px] text-mut">
            {speed.hours_per_circle === null ? t("pivots.calc.noCalibration") : t("pivots.calc.noFlow")}
          </p>
        ) : null}
        {canAddRow ? (
          <IfCanAdd part="pivots_gensets">
            <button type="button" className={cn(outlineButton, "mt-3 w-full")} onClick={() => setAdding(true)}>
              {t("pivots.calc.add", { pct })}
            </button>
          </IfCanAdd>
        ) : null}
      </section>
      <section className={cardClass}>
        <CardTitle title={t("pivots.calc.pluviometry")} tag={speed?.mm_per_h != null ? <Tag kind="calculated" /> : null} />
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-xl border border-[#C7D2C9] bg-[#F4F7F4] px-3 py-2">
            <p className="text-[18px] font-bold" dir="auto">
              {speed?.mm_per_circle != null ? `${num(speed.mm_per_circle, 2)} ${UNIT_MM}` : t("common.missing")}
            </p>
            <p className="text-[12px] text-mut">{t("pivots.calc.perCircle")}</p>
          </div>
          <div className="rounded-xl border border-[#C7D2C9] bg-[#F4F7F4] px-3 py-2">
            <p className="text-[18px] font-bold" dir="auto">
              {speed?.mm_per_h != null ? `${num(speed.mm_per_h, 2)} ${UNIT_MM_H}` : t("common.missing")}
            </p>
            <p className="text-[12px] text-mut">{t("pivots.calc.rate")}</p>
          </div>
        </div>
        <p className="mt-2 text-[12px] text-mut">
          {valid ? t("pivots.calc.pluvioNote") : t("pivots.calc.chooseSpeed")}
        </p>
        <Link to={`/blocks/${blockId}/pivot-settings#calibration`} className="mt-1 inline-flex min-h-11 items-center text-[13px] font-semibold text-pri">
          {t("pivots.calc.calibrationLink")}
        </Link>
      </section>
      {adding && speed?.hours_per_circle != null ? (
        <AddToCalibrationModal
          blockId={blockId}
          pct={pct}
          estimatedHours={speed.hours_per_circle}
          open
          onClose={() => setAdding(false)}
        />
      ) : null}
    </>
  )
}

function HourMeterCard({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const hourMeter = useHourMeter()
  const [open, setOpen] = useState(false)
  return (
    <section className={cardClass}>
      <CardTitle title={t("pivots.hourMeter.title")} tag={pivot.hour_meter_h !== null ? <Tag kind={pivot.sources.hour_meter_h} /> : null} />
      <p className="text-[26px] font-bold" dir="auto">
        {hourMeter(pivot.hour_meter_h)}
      </p>
      <p className="mt-1 text-[12px] text-mut">
        {pivot.hour_meter_set_at !== null
          ? t("pivots.hourMeter.setAt", { date: formatHistoryDate(pivot.hour_meter_set_at, lang, t("common.missing")) })
          : t("pivots.hourMeter.notSet")}
      </p>
      <IfCanAdd part="pivots_gensets">
        <button type="button" className={cn(outlineButton, "mt-3 w-full")} onClick={() => setOpen(true)}>
          {t("pivots.hourMeter.correct")}
        </button>
      </IfCanAdd>
      {open ? <HourMeterModal blockId={blockId} pivot={pivot} open onClose={() => setOpen(false)} /> : null}
    </section>
  )
}

function LogsCard({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t } = useTranslation()
  const logsQuery = usePivotLogs(blockId)
  const [adding, setAdding] = useState(false)
  const recent = logsQuery.data?.logs.slice(0, 3) ?? []
  return (
    <section className={cardClass}>
      <CardTitle title={t("pivots.logs.title")} />
      {logsQuery.isPending ? <div className="h-16 animate-pulse rounded-xl bg-[#E5E7EB]" /> : null}
      {logsQuery.isError ? (
        <button type="button" className="min-h-11 text-[13px] text-pri underline" onClick={() => void logsQuery.refetch()}>
          {t("common.retry")}
        </button>
      ) : null}
      {logsQuery.isSuccess && recent.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line px-3 py-4 text-[13px] text-mut">{t("pivots.logs.emptyText")}</p>
      ) : null}
      {recent.length > 0 ? (
        <div className="flex flex-col gap-2">
          {recent.map((log) => (
            <LogCard key={log.id} log={log} />
          ))}
        </div>
      ) : null}
      <IfCanAdd part="pivots_gensets" action="add_logs">
        <button type="button" className={cn(primaryButton, "mt-3 w-full")} onClick={() => setAdding(true)}>
          {t("pivots.logs.add")}
        </button>
      </IfCanAdd>
      <div className="mt-1 flex flex-wrap justify-between gap-2">
        <Link to={`/blocks/${blockId}/pivot-logs`} className="inline-flex min-h-11 items-center text-[13px] font-semibold text-pri">
          {t("pivots.logs.all")}
        </Link>
        <Link to={`/blocks/${blockId}/pivot-settings#history`} className="inline-flex min-h-11 items-center text-[13px] font-semibold text-pri">
          {t("pivots.history.link")}
        </Link>
      </div>
      {adding ? <PivotLogSheet blockId={blockId} pivot={pivot} log={null} open onClose={() => setAdding(false)} /> : null}
    </section>
  )
}

function GensetCard({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const { access } = useAuth()
  const machineId = pivot.genset_machine_id
  const machineQuery = useQuery({
    queryKey: ["machine", machineId],
    queryFn: () => apiGet<MachineDetail>(`/v1/machines/${machineId}`),
    enabled: machineId !== null && canSee(access, "pivots_gensets"),
  })
  const upkeepQuery = useUpkeep(machineId, canSee(access, "pivots_gensets"))
  const [upkeep, setUpkeep] = useState<UpkeepKind | null>(null)
  const lastRefuel = upkeepQuery.data?.entries.find((entry) => entry.kind === "refuel")
  if (machineId === null) {
    return (
      <section className={cardClass}>
        <CardTitle title={t("pivots.genset.title")} />
        <p className="text-[13px] text-mut">{t("pivots.genset.notLinked")}</p>
        <IfCanAdd part="pivots_gensets">
          <Link to={`/blocks/${blockId}/pivot-settings`} className={cn(outlineButton, "mt-3 w-full")}>
            {t("pivots.genset.link")}
          </Link>
        </IfCanAdd>
      </section>
    )
  }
  const machine = machineQuery.data
  const next = machine?.maintenance
    .filter((item) => item.due.next_due_h !== null || item.due.next_due_date !== null)
    .sort((a, b) => Number(b.due.overdue) - Number(a.due.overdue))[0]
  return (
    <section className={cardClass}>
      <CardTitle
        title={machine !== undefined ? t("pivots.genset.titleNamed", { name: machine.name }) : t("pivots.genset.title")}
        tag={next?.due.overdue ? <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">{t("pivots.genset.overdue")}</span> : null}
      />
      {machineQuery.isPending ? <p className="text-[13px] text-mut">{t("common.loading")}</p> : null}
      {machineQuery.isError ? (
        <button type="button" className="min-h-11 text-[13px] text-pri underline" onClick={() => void machineQuery.refetch()}>
          {t("common.retry")}
        </button>
      ) : null}
      {machine !== undefined ? (
        <>
          <Row
            label={t("pivots.genset.lastRefuel")}
            value={
              lastRefuel === undefined
                ? t("common.missing")
                : `${num(lastRefuel.fuel_l, 0)} ${UNIT_L} · ${formatHistoryDate(lastRefuel.date, lang, t("common.missing"))}`
            }
          />
          <Row
            label={t("pivots.genset.hours")}
            value={machine.current_engine_hours !== null ? `${num(machine.current_engine_hours, 0)} ${UNIT_HOURS}` : t("common.missing")}
            tag={machine.current_engine_hours_source === "calculated" ? <Tag kind="calculated" /> : null}
          />
          <Row
            label={t("pivots.genset.nextService")}
            value={
              next === undefined
                ? t("common.missing")
                : `${next.task} · ${
                    next.due.next_due_h !== null
                      ? `${num(next.due.next_due_h, 0)} ${UNIT_HOURS}`
                      : formatHistoryDate(next.due.next_due_date ?? "", lang, t("common.missing"))
                  }`
            }
          />
          <IfCanAdd part="pivots_gensets" action="add_logs">
            <div className="mt-3 grid grid-cols-2 gap-2">
              {UPKEEP_KINDS.map((kind) => (
                <button key={kind} type="button" className={outlineButton} onClick={() => setUpkeep(kind)}>
                  {t(`pivots.upkeep.action.${kind}`)}
                </button>
              ))}
            </div>
          </IfCanAdd>
          <Link to={`/team/machines/${machine.id}`} className={cn(outlineButton, "mt-2 w-full")}>
            {t("pivots.genset.open")}
          </Link>
        </>
      ) : null}
      {upkeep !== null ? <UpkeepModal machineId={machineId} kind={upkeep} onClose={() => setUpkeep(null)} /> : null}
    </section>
  )
}

function TankCard({ pivot }: { pivot: Pivot }) {
  const { t } = useTranslation()
  const num = useNumber()
  return (
    <section className={cardClass}>
      <CardTitle title={t("pivots.tank.title")} />
      <Row
        label={t("pivots.tank.volume")}
        value={pivot.fertigation_tank_l !== null ? `${num(pivot.fertigation_tank_l, 0)} ${UNIT_L}` : t("common.missing")}
        tag={pivot.fertigation_tank_l !== null ? <Tag kind="entered" /> : null}
      />
      <Row label={t("pivots.tank.dosePerHa")} value={t("pivots.notEnoughData")} />
      <p className="mt-2 text-[12px] text-mut">{t("pivots.tank.note")}</p>
    </section>
  )
}

function SprinklersCard({ pivot }: { pivot: Pivot }) {
  const { t } = useTranslation()
  const num = useNumber()
  const endGun = pivot.end_gun === null ? t("common.missing") : t(pivot.end_gun ? "pivots.endGun.yes" : "pivots.endGun.no")
  return (
    <section className={cardClass}>
      <CardTitle title={t("pivots.sprinklers.title")} tag={<Tag kind="entered" />} />
      <Row label={t("pivots.fields.flow_l_s")} value={pivot.flow_l_s !== null ? `${num(pivot.flow_l_s, 1)} ${UNIT_L_S}` : t("common.missing")} />
      <Row label={t("pivots.fields.nozzle_type")} value={pivot.nozzle_type ?? t("common.missing")} />
      <Row label={t("pivots.fields.nozzle_count")} value={pivot.nozzle_count !== null ? num(pivot.nozzle_count, 0) : t("common.missing")} />
      <Row label={t("pivots.fields.pressure_bar")} value={pivot.pressure_bar !== null ? `${num(pivot.pressure_bar, 1)} ${UNIT_BAR}` : t("common.missing")} />
      <Row label={t("pivots.fields.end_gun")} value={endGun} />
      <Row label={t("pivots.fields.overhang_m")} value={pivot.overhang_m !== null ? `${num(pivot.overhang_m, 1)} ${UNIT_M}` : t("common.missing")} />
    </section>
  )
}

/** Pivot block overview: speed calculator, pluviometry, hour meter, genset, tank, logs. */
export function PivotOverviewPage({ block }: { block: BlockDetail }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const num = useNumber()
  const { access } = useAuth()
  const sees = canSee(access, "pivots_gensets")
  const pivotQuery = usePivot(block.id, sees)
  const crop = cropLabel(block.crop, lang)
  const sub = [
    crop,
    block.gross_area_ha !== null ? `${num(block.gross_area_ha, 2)} ${UNIT_HA}` : null,
    block.radius_m !== null ? t("pivots.overview.radius", { radius: num(block.radius_m, 0), unit: UNIT_M }) : null,
  ]
    .filter((part) => part !== null)
    .join(" · ")

  let body
  if (!sees) {
    body = <p className={cn(cardClass, "text-[13px]")}>{t("pivots.overview.noPart")}</p>
  } else if (pivotQuery.isPending) {
    body = <div className="h-64 animate-pulse rounded-2xl bg-[#E5E7EB]" />
  } else if (pivotQuery.isError) {
    body = (
      <section className={cn(cardClass, "text-center")}>
        <p className="text-[13px]">{t("common.loadError")}</p>
        <button type="button" className={cn(primaryButton, "mt-3")} onClick={() => void pivotQuery.refetch()}>
          {t("common.retry")}
        </button>
      </section>
    )
  } else if (pivotQuery.data === null) {
    body = (
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("pivots.overview.emptyTitle")}</h2>
        <p className="mt-1 text-[13px] text-mut">{t("pivots.overview.emptyText")}</p>
        <IfCanAdd part="pivots_gensets">
          <Link to={`/blocks/${block.id}/pivot-setup?step=2`} className={cn(primaryButton, "mt-3")}>
            {t("pivots.overview.setUp")}
          </Link>
        </IfCanAdd>
      </section>
    )
  } else {
    const pivot = pivotQuery.data
    body = (
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-4">
          <SpeedCard blockId={block.id} pivot={pivot} />
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <HourMeterCard blockId={block.id} pivot={pivot} />
          <LogsCard blockId={block.id} pivot={pivot} />
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <GensetCard blockId={block.id} pivot={pivot} />
          <TankCard pivot={pivot} />
          <SprinklersCard pivot={pivot} />
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className={crumbClass}>{t("pivots.overview.crumb", { name: block.name })}</p>
          <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{block.name}</h1>
          <p className="mt-1 text-[13px] text-mut" dir="auto">
            {sub}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {sees ? (
            <Link to={`/blocks/${block.id}/pivot-settings`} className={outlineButton}>
              {t("pivots.overview.settings")}
            </Link>
          ) : null}
          <IfCanAdd part="blocks_maps">
            <IfCanAdd part="pivots_gensets">
              <Link to={`/blocks/${block.id}/pivot-setup?step=1`} className={primaryButton}>
                {t("pivots.overview.editSetup")}
              </Link>
            </IfCanAdd>
          </IfCanAdd>
        </div>
      </header>
      {block.status === "draft" ? (
        <p className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-[13px]">{t("pivots.overview.draft")}</p>
      ) : null}
      {body}
    </div>
  )
}
