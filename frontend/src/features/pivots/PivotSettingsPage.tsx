import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useLocation, useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { IfCanAdd } from "../../components/IfCanAdd"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { canAdd, canSee } from "../../lib/access"
import { formatNumber } from "../../lib/format"
import { crumbClass } from "../../lib/navStyles"
import { UNIT_BAR, UNIT_L, UNIT_L_S, UNIT_M } from "../../lib/units"
import { cn } from "../../lib/utils"
import { ErrorRow, LoadingRow } from "../blocks/Status"
import type { BlockDetail } from "../blocks/types"
import { activeLang } from "../blocks/types"
import { integerKind } from "../blocks/wizard/numbers"
import type { MachineList } from "../team/types"
import {
  calibrationKey,
  errorMessages,
  historyKey,
  pivotKey,
  pivotPath,
  pivotWrite,
  useCalibration,
  usePivot,
  usePivotHistory,
} from "./api"
import { DirectionChoice, EndGunChoice } from "./PivotSteps"
import type { Calibration, Pivot, PivotDirection, PivotHistoryRow } from "./types"
import {
  CalibrationEditor,
  Field,
  FormError,
  HourMeterModal,
  Tag,
  cardClass,
  checkRows,
  draftRows,
  inputClass,
  optionalPositive,
  outlineButton,
  primaryButton,
  type DraftRow,
  useHourMeter,
} from "./ui"

function SettingsForm({ blockId, pivot, editable }: { blockId: string; pivot: Pivot; editable: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { currentFarmId, access } = useAuth()
  const machinesQuery = useQuery({
    queryKey: ["machines", currentFarmId],
    queryFn: () => apiGet<MachineList>(`/v1/farms/${currentFarmId}/machines`),
    enabled: currentFarmId !== null && canSee(access, "pivots_gensets"),
  })
  const initial = {
    name: pivot.name,
    flow_l_s: pivot.flow_l_s ?? "",
    nozzle_count: pivot.nozzle_count === null ? "" : String(pivot.nozzle_count),
    nozzle_type: pivot.nozzle_type ?? "",
    pressure_bar: pivot.pressure_bar ?? "",
    overhang_m: pivot.overhang_m ?? "",
    fertigation_tank_l: pivot.fertigation_tank_l ?? "",
    genset_machine_id: pivot.genset_machine_id ?? "",
    reason: "",
  }
  const [values, setValues] = useState(initial)
  const [direction, setDirection] = useState<PivotDirection>(pivot.default_direction)
  const [endGun, setEndGun] = useState<boolean | null>(pivot.end_gun)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  function set(key: keyof typeof values, value: string) {
    setValues((current) => ({ ...current, [key]: value }))
    setSaved(false)
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (values.name.trim() === "") next.name = "pivots.errors.nameRequired"
    const flow = optionalPositive(values.flow_l_s)
    if (flow.error !== null) next.flow_l_s = flow.error
    const count = values.nozzle_count.trim()
    if (count !== "" && integerKind(count) !== "ok") next.nozzle_count = "blocks.errors.whole"
    const pressure = optionalPositive(values.pressure_bar)
    if (pressure.error !== null) next.pressure_bar = pressure.error
    const overhang = optionalPositive(values.overhang_m, true)
    if (overhang.error !== null) next.overhang_m = overhang.error
    const tank = optionalPositive(values.fertigation_tank_l)
    if (tank.error !== null) next.fertigation_tank_l = tank.error
    setErrors(next)
    setGeneral(null)
    if (Object.keys(next).length > 0) return
    setBusy(true)
    try {
      const body = pivotWrite(
        pivot,
        {
          name: values.name.trim(),
          default_direction: direction,
          flow_l_s: flow.wire,
          nozzle_count: count === "" ? null : count,
          nozzle_type: values.nozzle_type.trim() === "" ? null : values.nozzle_type.trim(),
          pressure_bar: pressure.wire,
          end_gun: endGun,
          overhang_m: overhang.wire,
          fertigation_tank_l: tank.wire,
          genset_machine_id: values.genset_machine_id === "" ? null : values.genset_machine_id,
          ...(values.reason.trim() !== "" ? { reason: values.reason.trim() } : {}),
        },
        pivot.name,
      )
      const out = await apiSend<Pivot>("PUT", pivotPath(blockId), body, { "If-Match": String(pivot.version) })
      queryClient.setQueryData(pivotKey(blockId), out)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: historyKey(blockId) }),
        queryClient.invalidateQueries({ queryKey: calibrationKey(blockId) }),
        queryClient.invalidateQueries({ queryKey: ["pivot", blockId, "speed"] }),
      ])
      setValues((current) => ({ ...current, reason: "" }))
      setSaved(true)
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  const machines = (machinesQuery.data?.machines ?? []).filter((item) => item.category !== "implement")
  const input = (key: keyof typeof values, mode: "decimal" | "numeric" | "text" = "decimal") => (
    <input
      className={inputClass}
      inputMode={mode}
      value={values[key]}
      disabled={!editable}
      maxLength={mode === "text" ? 255 : undefined}
      onChange={(event) => set(key, event.target.value)}
    />
  )
  return (
    <form className={cardClass} onSubmit={(event) => void submit(event)} noValidate>
      <h2 className="mb-3 text-[15px] font-bold">{t("pivots.settings.fieldsTitle")}</h2>
      <fieldset disabled={!editable} className="grid min-w-0 gap-4 sm:grid-cols-2">
        <Field label={t("pivots.fields.name")} tag="required" error={errors.name}>
          {input("name", "text")}
        </Field>
        <Field label={t("pivots.fields.flow_l_s")} unit={UNIT_L_S} tag="optional" error={errors.flow_l_s}>
          {input("flow_l_s")}
        </Field>
        <DirectionChoice value={direction} onChange={(value) => { setDirection(value); setSaved(false) }} disabled={!editable} />
        <EndGunChoice value={endGun} onChange={(value) => { setEndGun(value); setSaved(false) }} disabled={!editable} />
        <Field label={t("pivots.fields.nozzle_count")} tag="optional" error={errors.nozzle_count}>
          {input("nozzle_count", "numeric")}
        </Field>
        <Field label={t("pivots.fields.nozzle_type")} tag="optional" error={errors.nozzle_type}>
          {input("nozzle_type", "text")}
        </Field>
        <Field label={t("pivots.fields.pressure_bar")} unit={UNIT_BAR} tag="optional" error={errors.pressure_bar}>
          {input("pressure_bar")}
        </Field>
        <Field label={t("pivots.fields.overhang_m")} unit={UNIT_M} tag="optional" error={errors.overhang_m}>
          {input("overhang_m")}
        </Field>
        <Field label={t("pivots.fields.fertigation_tank_l")} unit={UNIT_L} tag="optional" error={errors.fertigation_tank_l}>
          {input("fertigation_tank_l")}
        </Field>
        <Field label={t("pivots.fields.genset_machine_id")} tag="optional" error={errors.genset_machine_id}>
          <select
            className={inputClass}
            value={values.genset_machine_id}
            onChange={(event) => set("genset_machine_id", event.target.value)}
          >
            <option value="">{machinesQuery.isPending ? t("common.loading") : t("pivots.genset.none")}</option>
            {pivot.genset_machine_id !== null && !machines.some((item) => item.id === pivot.genset_machine_id) ? (
              <option value={pivot.genset_machine_id}>{t("pivots.genset.linked")}</option>
            ) : null}
            {machines.map((machine) => (
              <option key={machine.id} value={machine.id}>
                {machine.name}
              </option>
            ))}
          </select>
        </Field>
        {editable ? (
          <Field label={t("pivots.reason")} tag="optional">
            {input("reason", "text")}
          </Field>
        ) : null}
      </fieldset>
      <FormError message={general} />
      {editable ? (
        <div className="mt-4 flex items-center justify-end gap-3">
          {saved ? <span className="text-[13px] text-pri">{t("pivots.settings.saved")}</span> : null}
          <button type="submit" className={primaryButton} disabled={busy}>
            {busy ? t("pivots.saving") : t("pivots.save")}
          </button>
        </div>
      ) : null}
    </form>
  )
}

function CalibrationSection({ blockId, editable }: { blockId: string; editable: boolean }) {
  const { t } = useTranslation()
  const query = useCalibration(blockId)
  return (
    <section id="calibration" className={cn(cardClass, "scroll-mt-20")}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-bold">{t("pivots.settings.calibrationTitle")}</h2>
        <Tag kind="entered" />
      </div>
      <p className="mb-3 text-[13px] text-mut">{t("pivots.speeds.intro")}</p>
      {query.data === undefined ? (
        query.isPending ? <LoadingRow /> : <ErrorRow onRetry={() => void query.refetch()} />
      ) : (
        <CalibrationForm key={query.data.version} blockId={blockId} calibration={query.data} editable={editable} />
      )}
    </section>
  )
}

function CalibrationForm({ blockId, calibration, editable }: { blockId: string; calibration: Calibration; editable: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [rows, setRows] = useState<DraftRow[]>(() => draftRows(calibration.rows))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function save() {
    const checked = checkRows(rows)
    setErrors(checked.errors)
    setGeneral(null)
    if (checked.body === null) return
    setBusy(true)
    try {
      await apiSend<Calibration>(
        "PUT",
        `${pivotPath(blockId)}/calibration`,
        { rows: checked.body },
        { "If-Match": String(calibration.version) },
      )
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: pivotKey(blockId) }),
        queryClient.invalidateQueries({ queryKey: calibrationKey(blockId) }),
        queryClient.invalidateQueries({ queryKey: historyKey(blockId) }),
        queryClient.invalidateQueries({ queryKey: ["pivot", blockId, "speed"] }),
      ])
    } catch (caught) {
      const messages = errorMessages(caught)
      setGeneral(messages.general ?? Object.values(messages.fields)[0] ?? null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <CalibrationEditor rows={rows} onChange={setRows} errors={errors} disabled={!editable} />
      <FormError message={general} />
      {editable ? (
        <div className="mt-3 flex justify-end">
          <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
            {busy ? t("pivots.saving") : t("pivots.settings.saveCalibration")}
          </button>
        </div>
      ) : null}
    </div>
  )
}

function HourMeterSection({ blockId, pivot }: { blockId: string; pivot: Pivot }) {
  const { t } = useTranslation()
  const hourMeter = useHourMeter()
  const [open, setOpen] = useState(false)
  return (
    <section className={cardClass}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-bold">{t("pivots.hourMeter.title")}</h2>
        {pivot.hour_meter_h !== null ? <Tag kind={pivot.sources.hour_meter_h} /> : null}
      </div>
      <p className="text-[22px] font-bold" dir="auto">
        {hourMeter(pivot.hour_meter_h)}
      </p>
      <IfCanAdd part="pivots_gensets">
        <button type="button" className={cn(outlineButton, "mt-3")} onClick={() => setOpen(true)}>
          {t("pivots.hourMeter.correct")}
        </button>
      </IfCanAdd>
      {open ? <HourMeterModal blockId={blockId} pivot={pivot} open onClose={() => setOpen(false)} /> : null}
    </section>
  )
}

function fieldLabel(field: string, t: (key: string, options?: Record<string, unknown>) => string): string {
  const speed = /^speed_(\d+)$/.exec(field)
  if (speed !== null) return t("pivots.history.speedRow", { pct: speed[1] })
  return t(`pivots.fields.${field}`, { defaultValue: field })
}

function useValueText(machines: MachineList | undefined) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const hourMeter = useHourMeter()
  return (field: string, value: unknown): string => {
    if (value === null || value === undefined) return t("common.missing")
    if (field === "hour_meter_h" && (typeof value === "string" || typeof value === "number")) {
      return hourMeter(value)
    }
    if (typeof value === "boolean") return t(value ? "pivots.endGun.yes" : "pivots.endGun.no")
    if (field === "default_direction" && (value === "forward" || value === "reverse")) {
      return t(`pivots.direction.${value}`)
    }
    if (field === "genset_machine_id" && typeof value === "string") {
      return machines?.machines.find((item) => item.id === value)?.name ?? t("pivots.genset.linked")
    }
    if ((typeof value === "string" || typeof value === "number") && /^-?\d+(\.\d+)?$/.test(String(value))) {
      const text = String(value)
      const places = text.includes(".") ? text.split(".")[1].length : 0
      return formatNumber(Number(text), places, lang)
    }
    return String(value)
  }
}

function HistorySection({ blockId }: { blockId: string }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { currentFarmId, access } = useAuth()
  const query = usePivotHistory(blockId)
  const machinesQuery = useQuery({
    queryKey: ["machines", currentFarmId],
    queryFn: () => apiGet<MachineList>(`/v1/farms/${currentFarmId}/machines`),
    enabled: currentFarmId !== null && canSee(access, "pivots_gensets"),
  })
  const valueText = useValueText(machinesQuery.data)
  const when = (value: string) =>
    new Intl.DateTimeFormat(`${lang}-u-nu-latn`, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value))
  return (
    <section id="history" className={cn(cardClass, "scroll-mt-20")}>
      <h2 className="mb-2 text-[15px] font-bold">{t("pivots.history.title")}</h2>
      {query.isPending ? <LoadingRow /> : null}
      {query.isError ? <ErrorRow onRetry={() => void query.refetch()} /> : null}
      {query.data?.length === 0 ? <p className="text-[13px] text-mut">{t("pivots.history.empty")}</p> : null}
      <ol className="flex flex-col">
        {(query.data ?? []).map((row: PivotHistoryRow) => (
          <li key={row.id} className="border-b border-line py-3 last:border-b-0">
            <p className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
              <span className="font-semibold">
                {t(`pivots.history.entity.${row.entity_type}`)} · {row.user_name ?? t("common.missing")}
              </span>
              <span className="text-[12px] text-mut">{when(row.changed_at)}</span>
            </p>
            <ul className="mt-1 flex flex-col gap-0.5 text-[13px]">
              {Object.entries(row.diff ?? {}).map(([field, pair]) => (
                <li key={field}>
                  <span className="text-mut">{fieldLabel(field, t)}: </span>
                  <span dir="auto">{valueText(field, pair[0])}</span>
                  <span aria-hidden="true"> → </span>
                  <span className="sr-only">{t("pivots.history.to")}</span>
                  <span dir="auto" className="font-semibold">{valueText(field, pair[1])}</span>
                </li>
              ))}
            </ul>
            {row.reason !== null ? (
              <p className="mt-1 text-[12px] text-mut">{t("pivots.history.reason", { reason: row.reason })}</p>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  )
}

/** Pivot settings: every field (If-Match), calibration table, hour meter correction, history. */
export function PivotSettingsPage() {
  const { t } = useTranslation()
  const { blockId } = useParams()
  const { hash } = useLocation()
  const { access } = useAuth()
  const sees = canSee(access, "pivots_gensets")
  const editable = canAdd(access, "pivots_gensets")
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined,
  })
  const pivotQuery = usePivot(blockId, sees)
  const ready = pivotQuery.data !== undefined && pivotQuery.data !== null

  useEffect(() => {
    if (!ready || hash === "") return
    document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [ready, hash])

  if (blockId === undefined) return null
  const block = blockQuery.data
  let body
  if (!sees) {
    body = <p className={cn(cardClass, "text-[13px]")}>{t("pivots.overview.noPart")}</p>
  } else if (pivotQuery.isPending) {
    body = <section className={cardClass}><LoadingRow /></section>
  } else if (pivotQuery.isError) {
    const notPivot = pivotQuery.error instanceof ApiError && pivotQuery.error.status === 422
    body = notPivot ? (
      <p className={cn(cardClass, "text-[13px]")}>{t("pivots.errors.notAPivot")}</p>
    ) : (
      <section className={cardClass}><ErrorRow onRetry={() => void pivotQuery.refetch()} /></section>
    )
  } else if (pivotQuery.data === null) {
    body = (
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("pivots.overview.emptyTitle")}</h2>
        <p className="mt-1 text-[13px] text-mut">{t("pivots.overview.emptyText")}</p>
        <IfCanAdd part="pivots_gensets">
          <Link to={`/blocks/${blockId}/pivot-setup?step=2`} className={cn(primaryButton, "mt-3")}>
            {t("pivots.overview.setUp")}
          </Link>
        </IfCanAdd>
      </section>
    )
  } else {
    const pivot = pivotQuery.data
    body = (
      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <SettingsForm blockId={blockId} pivot={pivot} editable={editable} />
          <CalibrationSection blockId={blockId} editable={editable} />
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <HourMeterSection blockId={blockId} pivot={pivot} />
          <HistorySection blockId={blockId} />
        </div>
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <header>
        <p className={crumbClass}>{t("pivots.overview.crumb", { name: block?.name ?? t("common.loading") })}</p>
        <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{t("pivots.settings.title")}</h1>
        {!editable && sees ? <p className="mt-1 text-[13px] text-mut">{t("pivots.settings.readOnly")}</p> : null}
      </header>
      {body}
    </div>
  )
}
