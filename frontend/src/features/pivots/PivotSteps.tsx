import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { UNIT_BAR, UNIT_HOURS, UNIT_L, UNIT_L_S, UNIT_M } from "../../lib/units"
import { cn } from "../../lib/utils"
import { ErrorRow, LoadingRow } from "../blocks/Status"
import type { BlockDetail } from "../blocks/types"
import { integerKind } from "../blocks/wizard/numbers"
import type { MachineList } from "../team/types"
import {
  calibrationKey,
  errorMessages,
  historyKey,
  pivotErrorKey,
  pivotKey,
  pivotPath,
  pivotWrite,
  useCalibration,
  usePivot,
} from "./api"
import type { StepProps } from "./PivotWizardPage"
import type { Calibration, Pivot, PivotDirection } from "./types"
import {
  CalibrationEditor,
  Field,
  StepFooter,
  cardClass,
  checkRows,
  draftRows,
  inputClass,
  optionalPositive,
  type DraftRow,
} from "./ui"

function Choice({
  selected,
  onClick,
  children,
}: {
  selected: boolean
  onClick: () => void
  children: string
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={cn(
        "inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold",
        selected ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white",
      )}
    >
      {children}
    </button>
  )
}

export function DirectionChoice({
  value,
  onChange,
  disabled = false,
}: {
  value: PivotDirection
  onChange: (value: PivotDirection) => void
  disabled?: boolean
}) {
  const { t } = useTranslation()
  return (
    <fieldset disabled={disabled} className="min-w-0">
      <legend className="mb-1.5 text-[13px] font-semibold">{t("pivots.fields.default_direction")}</legend>
      <div className="flex flex-wrap gap-2">
        {(["forward", "reverse"] as const).map((item) => (
          <Choice key={item} selected={value === item} onClick={() => onChange(item)}>
            {t(`pivots.direction.${item}`)}
          </Choice>
        ))}
      </div>
    </fieldset>
  )
}

export function EndGunChoice({
  value,
  onChange,
  disabled = false,
}: {
  value: boolean | null
  onChange: (value: boolean | null) => void
  disabled?: boolean
}) {
  const { t } = useTranslation()
  const options: { key: string; value: boolean | null }[] = [
    { key: "yes", value: true },
    { key: "no", value: false },
    { key: "unknown", value: null },
  ]
  return (
    <fieldset disabled={disabled} className="min-w-0">
      <legend className="mb-1.5 text-[13px] font-semibold">{t("pivots.fields.end_gun")}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((item) => (
          <Choice key={item.key} selected={value === item.value} onClick={() => onChange(item.value)}>
            {t(`pivots.endGun.${item.key}`)}
          </Choice>
        ))}
      </div>
    </fieldset>
  )
}

async function refresh(queryClient: ReturnType<typeof useQueryClient>, blockId: string) {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: pivotKey(blockId) }),
    queryClient.invalidateQueries({ queryKey: calibrationKey(blockId) }),
    queryClient.invalidateQueries({ queryKey: historyKey(blockId) }),
  ])
}

function reasonFor(block: BlockDetail, reason: string): { reason?: string } {
  return block.status === "complete" && reason.trim() !== "" ? { reason: reason.trim() } : {}
}

function StepLoading({ query }: { query: { isPending: boolean; refetch: () => unknown } }) {
  return (
    <section className={cardClass}>
      {query.isPending ? <LoadingRow /> : <ErrorRow onRetry={() => void query.refetch()} />}
    </section>
  )
}

/** Step 2: pivot name, flow, default direction, hour meter at setup. */
export function PivotStep(props: StepProps) {
  const query = usePivot(props.block.id)
  if (query.data === undefined) return <StepLoading query={query} />
  return <PivotForm {...props} pivot={query.data} />
}

function PivotForm({ block, reason, goNext, goBack, pivot }: StepProps & { pivot: Pivot | null }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [name, setName] = useState(pivot?.name ?? block.name)
  const [flow, setFlow] = useState(pivot?.flow_l_s ?? "")
  const [direction, setDirection] = useState<PivotDirection>(pivot?.default_direction ?? "forward")
  const [meter, setMeter] = useState(pivot?.hour_meter_h ?? "")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (name.trim() === "") next.name = "pivots.errors.nameRequired"
    const flowWire = optionalPositive(flow)
    if (flowWire.error !== null) next.flow_l_s = flowWire.error
    const meterWire = optionalPositive(meter, true)
    if (meterWire.error !== null) next.value_h = "pivots.errors.hourMeterInvalid"
    setErrors(next)
    setGeneral(null)
    if (Object.keys(next).length > 0) return
    setBusy(true)
    try {
      const body = pivotWrite(
        pivot,
        { name: name.trim(), default_direction: direction, flow_l_s: flowWire.wire, ...reasonFor(block, reason) },
        name.trim(),
      )
      let saved = await apiSend<Pivot>(
        "PUT",
        pivotPath(block.id),
        body,
        pivot === null ? undefined : { "If-Match": String(pivot.version) },
      )
      const meterChanged =
        meterWire.wire !== null &&
        (saved.hour_meter_h === null || Number(saved.hour_meter_h) !== Number(meterWire.wire))
      if (meterChanged) {
        saved = await apiSend<Pivot>(
          "PUT",
          `${pivotPath(block.id)}/hour-meter`,
          { value_h: meterWire.wire, reason: t("pivots.wizard.hourMeterReason") },
          { "If-Match": String(saved.version) },
        )
      }
      queryClient.setQueryData(pivotKey(block.id), saved)
      await refresh(queryClient, block.id)
      goNext()
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className={cardClass} onSubmit={(event) => void submit(event)} noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("pivots.fields.name")} tag="required" error={errors.name}>
          <input
            className={inputClass}
            value={name}
            maxLength={255}
            autoComplete="off"
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <Field label={t("pivots.fields.flow_l_s")} unit={UNIT_L_S} tag="optional" error={errors.flow_l_s}>
          <input className={inputClass} inputMode="decimal" value={flow} onChange={(event) => setFlow(event.target.value)} />
        </Field>
        <DirectionChoice value={direction} onChange={setDirection} />
        <Field label={t("pivots.fields.hour_meter_start")} unit={UNIT_HOURS} tag="optional" error={errors.value_h}>
          <input className={inputClass} inputMode="decimal" value={meter} onChange={(event) => setMeter(event.target.value)} />
        </Field>
      </div>
      <p className="mt-3 text-[12px] text-mut">{t("pivots.wizard.flowHint")}</p>
      <StepFooter onBack={goBack} busy={busy} general={general} />
    </form>
  )
}

function NeedPivot({ goBack }: { goBack: () => void }) {
  const { t } = useTranslation()
  return (
    <section className={cardClass}>
      <p className="text-[13px]">{t("pivots.errors.notSet")}</p>
      <button type="button" className="mt-3 min-h-11 text-[13px] font-semibold text-pri underline" onClick={goBack}>
        {t("blocks.back")}
      </button>
    </section>
  )
}

/** Step 3: the speed calibration table (speed % -> hours per circle). */
export function SpeedsStep(props: StepProps) {
  const query = useCalibration(props.block.id)
  if (query.error instanceof ApiError && query.error.code === "pivot.not_set") {
    return <NeedPivot goBack={props.goBack} />
  }
  if (query.data === undefined) return <StepLoading query={query} />
  return <SpeedsForm {...props} calibration={query.data} />
}

function SpeedsForm({ block, reason, goNext, goBack, calibration }: StepProps & { calibration: Calibration }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [rows, setRows] = useState<DraftRow[]>(() => draftRows(calibration.rows))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const checked = checkRows(rows)
    setErrors(checked.errors)
    setGeneral(null)
    if (checked.body === null) return
    setBusy(true)
    try {
      await apiSend<Calibration>(
        "PUT",
        `${pivotPath(block.id)}/calibration`,
        { rows: checked.body, ...reasonFor(block, reason) },
        { "If-Match": String(calibration.version) },
      )
      await refresh(queryClient, block.id)
      goNext()
    } catch (caught) {
      const messages = errorMessages(caught)
      setGeneral(messages.general ?? Object.values(messages.fields)[0] ?? null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className={cardClass} onSubmit={(event) => void submit(event)} noValidate>
      <p className="mb-3 text-[13px] text-mut">{t("pivots.speeds.intro")}</p>
      <CalibrationEditor rows={rows} onChange={setRows} errors={errors} />
      <StepFooter onBack={goBack} busy={busy} general={general} />
    </form>
  )
}

const STEP_OF_FIELD: Record<string, number> = {
  outline: 1,
  shape: 1,
  pivot: 2,
  net_area_ha: 4,
  crop_id: 4,
  planting: 4,
}

/** Step 5 (optional): sprinklers, fertigation tank and genset; then the block is completed. */
export function SprinklersStep(props: StepProps) {
  const query = usePivot(props.block.id)
  if (query.data === undefined) return <StepLoading query={query} />
  if (query.data === null) return <NeedPivot goBack={props.goBack} />
  return <SprinklersForm {...props} pivot={query.data} />
}

function SprinklersForm({ block, reason, goBack, pivot }: StepProps & { pivot: Pivot }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { currentFarmId } = useAuth()
  const machinesQuery = useQuery({
    queryKey: ["machines", currentFarmId],
    queryFn: () => apiGet<MachineList>(`/v1/farms/${currentFarmId}/machines`),
    enabled: currentFarmId !== null,
  })
  const [values, setValues] = useState({
    nozzle_count: pivot.nozzle_count === null ? "" : String(pivot.nozzle_count),
    nozzle_type: pivot.nozzle_type ?? "",
    pressure_bar: pivot.pressure_bar ?? "",
    overhang_m: pivot.overhang_m ?? "",
    fertigation_tank_l: pivot.fertigation_tank_l ?? "",
    genset_machine_id: pivot.genset_machine_id ?? "",
  })
  const [endGun, setEndGun] = useState<boolean | null>(pivot.end_gun)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [missing, setMissing] = useState<string[]>([])
  const [busy, setBusy] = useState(false)

  function set(key: keyof typeof values, value: string) {
    setValues((current) => ({ ...current, [key]: value }))
  }

  async function complete() {
    const fresh = queryClient.getQueryData<BlockDetail>(["block", block.id]) ?? block
    try {
      const done = await apiSend<BlockDetail>("POST", `/v1/blocks/${block.id}/complete`, undefined, {
        "If-Match": String(fresh.version),
      })
      queryClient.setQueryData(["block", block.id], done)
      await queryClient.invalidateQueries({ queryKey: ["blocks", currentFarmId] })
      void navigate(`/blocks/${block.id}/overview`)
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "block.incomplete") {
        setMissing(Object.keys(caught.fields).map((field) => `${field}:${caught.fields[field]}`))
        return
      }
      setGeneral(errorMessages(caught).general)
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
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
    setMissing([])
    if (Object.keys(next).length > 0) return
    setBusy(true)
    try {
      const saved = await apiSend<Pivot>(
        "PUT",
        pivotPath(block.id),
        pivotWrite(
          pivot,
          {
            nozzle_count: count === "" ? null : count,
            nozzle_type: values.nozzle_type.trim() === "" ? null : values.nozzle_type.trim(),
            pressure_bar: pressure.wire,
            end_gun: endGun,
            overhang_m: overhang.wire,
            fertigation_tank_l: tank.wire,
            genset_machine_id: values.genset_machine_id === "" ? null : values.genset_machine_id,
            ...reasonFor(block, reason),
          },
          pivot.name,
        ),
        { "If-Match": String(pivot.version) },
      )
      queryClient.setQueryData(pivotKey(block.id), saved)
      await refresh(queryClient, block.id)
      await complete()
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  async function skip() {
    setBusy(true)
    setGeneral(null)
    setMissing([])
    try {
      await complete()
    } finally {
      setBusy(false)
    }
  }

  const machines = (machinesQuery.data?.machines ?? []).filter((item) => item.category !== "implement")
  return (
    <form className={cardClass} onSubmit={(event) => void submit(event)} noValidate>
      <p className="mb-3 text-[13px] text-mut">{t("pivots.sprinklers.intro")}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("pivots.fields.nozzle_count")} tag="optional" error={errors.nozzle_count}>
          <input className={inputClass} inputMode="numeric" value={values.nozzle_count} onChange={(event) => set("nozzle_count", event.target.value)} />
        </Field>
        <Field label={t("pivots.fields.nozzle_type")} tag="optional" error={errors.nozzle_type}>
          <input className={inputClass} maxLength={255} value={values.nozzle_type} onChange={(event) => set("nozzle_type", event.target.value)} />
        </Field>
        <Field label={t("pivots.fields.pressure_bar")} unit={UNIT_BAR} tag="optional" error={errors.pressure_bar}>
          <input className={inputClass} inputMode="decimal" value={values.pressure_bar} onChange={(event) => set("pressure_bar", event.target.value)} />
        </Field>
        <Field label={t("pivots.fields.overhang_m")} unit={UNIT_M} tag="optional" error={errors.overhang_m}>
          <input className={inputClass} inputMode="decimal" value={values.overhang_m} onChange={(event) => set("overhang_m", event.target.value)} />
        </Field>
        <EndGunChoice value={endGun} onChange={setEndGun} />
        <Field label={t("pivots.fields.fertigation_tank_l")} unit={UNIT_L} tag="optional" error={errors.fertigation_tank_l}>
          <input className={inputClass} inputMode="decimal" value={values.fertigation_tank_l} onChange={(event) => set("fertigation_tank_l", event.target.value)} />
        </Field>
        <Field label={t("pivots.fields.genset_machine_id")} tag="optional" error={errors.genset_machine_id}>
          <select
            className={inputClass}
            value={values.genset_machine_id}
            disabled={machinesQuery.isPending}
            onChange={(event) => set("genset_machine_id", event.target.value)}
          >
            <option value="">{machinesQuery.isPending ? t("common.loading") : t("pivots.genset.none")}</option>
            {machines.map((machine) => (
              <option key={machine.id} value={machine.id}>
                {machine.name}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {machinesQuery.isError ? <p className="mt-2 text-[12px] text-mut">{t("pivots.genset.listError")}</p> : null}
      {missing.length > 0 ? (
        <div role="alert" className="mt-4 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-3 text-[13px]">
          <p className="font-semibold">{t("pivots.wizard.incomplete")}</p>
          <ul className="mt-1 flex flex-col">
            {missing.map((item) => {
              const [field, code] = item.split(":")
              const step = STEP_OF_FIELD[field] ?? 1
              return (
                <li key={item}>
                  <button
                    type="button"
                    className="min-h-11 text-start text-pri underline"
                    onClick={() => void navigate(`/blocks/${block.id}/pivot-setup?step=${step}`)}
                  >
                    {t(pivotErrorKey(code))}
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      ) : null}
      <StepFooter
        onBack={goBack}
        busy={busy}
        general={general}
        onSkip={() => void skip()}
        nextLabel={t("pivots.wizard.finish")}
      />
    </form>
  )
}
