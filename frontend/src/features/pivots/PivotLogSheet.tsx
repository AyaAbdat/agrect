import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Plus, Trash2 } from "lucide-react"
import { useEffect, useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Drawer } from "../../components/Drawer"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { UNIT_G_L, UNIT_HA, UNIT_HOURS, UNIT_KG_HA, UNIT_L, UNIT_MM, UNIT_PERCENT } from "../../lib/units"
import { cn } from "../../lib/utils"
import { decimalKind, integerKind } from "../blocks/wizard/numbers"
import type { Product, ProductList } from "../journal/types"
import { DoneByField } from "../team/DoneByField"
import { farmToday } from "../weather/format"
import { errorMessages, pivotKey, pivotPath } from "./api"
import type {
  LogUnit,
  Pivot,
  PivotDirection,
  PivotLog,
  PivotLogCalc,
  PivotLogKind,
  PivotLogWrite,
} from "./types"
import { Field, FormError, Tag, cardClass, inputClass, optionalPositive, outlineButton, primaryButton, useNumber } from "./ui"
import { DateInput } from "../../components/DateInput"

type ProductRow = { key: string; product_id: string; quantity: string }

let rowSeq = 0
function newRow(product_id = "", quantity = ""): ProductRow {
  rowSeq += 1
  return { key: `row-${rowSeq}`, product_id, quantity }
}

/** The log unit a product is taken in: mass products in kg, liquids in L; counted ones cannot be used. */
export function logUnit(product: Product | undefined): LogUnit | null {
  if (product === undefined) return null
  if (product.unit === "kg" || product.unit === "g") return "kg"
  if (product.unit === "l" || product.unit === "ml") return "l"
  return null
}

function useDebounced<T>(value: T, ms: number): T {
  const [current, setCurrent] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setCurrent(value), ms)
    return () => window.clearTimeout(timer)
  }, [value, ms])
  return current
}

type Draft = {
  kind: PivotLogKind | null
  date: string
  time: string
  speed: string
  direction: PivotDirection
  entered: "hours" | "circles"
  amount: string
  tank: string
  notes: string
  doneBy: string | null
  rows: ProductRow[]
}

function draftFrom(log: PivotLog | null, pivot: Pivot, today: string): Draft {
  if (log === null) {
    return {
      kind: null,
      date: today,
      time: "",
      speed: "",
      direction: pivot.default_direction,
      entered: "hours",
      amount: "",
      tank: pivot.fertigation_tank_l ?? "",
      notes: "",
      doneBy: null,
      rows: [newRow()],
    }
  }
  return {
    kind: log.kind,
    date: log.date,
    time: log.start_time ?? "",
    speed: String(log.speed_pct),
    direction: log.direction,
    entered: log.entered,
    amount: (log.entered === "hours" ? log.hours : log.circles) ?? "",
    tank: log.tank_fill_l ?? "",
    notes: log.notes ?? "",
    doneBy: log.done_by?.worker_id ?? null,
    rows: log.products.length > 0 ? log.products.map((row) => newRow(row.product_id, row.quantity)) : [newRow()],
  }
}

/** The request body, or field errors (translation keys) when the draft is not complete. */
function buildBody(
  draft: Draft,
  products: Product[],
): { body: PivotLogWrite | null; errors: Record<string, string> } {
  const errors: Record<string, string> = {}
  if (draft.kind === null) return { body: null, errors: { kind: "pivots.logs.errors.kind" } }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.date)) errors.date = "pivots.logs.errors.date"
  const speed = Number(draft.speed)
  if (integerKind(draft.speed) !== "ok" || speed < 1 || speed > 100) errors.speed_pct = "pivots.errors.speedRange"
  if (decimalKind(draft.amount) !== "ok") errors.amount = "blocks.errors.positive"
  const tank = optionalPositive(draft.tank)
  if (tank.error !== null) errors.tank_fill_l = tank.error
  const lines: PivotLogWrite["products"] = []
  if (draft.kind === "fertigation") {
    draft.rows.forEach((row, index) => {
      if (row.product_id === "" && row.quantity.trim() === "" && draft.rows.length > 1) return
      const unit = logUnit(products.find((product) => product.id === row.product_id))
      if (row.product_id === "" || unit === null) {
        errors[`products.${index}.product_id`] = "pivots.logs.errors.productPick"
        return
      }
      if (decimalKind(row.quantity) !== "ok") {
        errors[`products.${index}.quantity`] = "blocks.errors.positive"
        return
      }
      lines.push({ product_id: row.product_id, quantity: row.quantity.trim().replace(",", "."), unit })
    })
    if (lines.length === 0 && errors["products.0.product_id"] === undefined) {
      errors["products.0.product_id"] = "pivots.logs.errors.productsRequired"
    }
  }
  if (Object.keys(errors).length > 0) return { body: null, errors }
  const amount = draft.amount.trim().replace(",", ".")
  return {
    body: {
      kind: draft.kind,
      date: draft.date,
      // Wall time in the farm's zone; the server turns it into start_at (P2d-fix).
      start_time: draft.time !== "" ? draft.time.slice(0, 5) : null,
      speed_pct: speed,
      direction: draft.direction,
      hours: draft.entered === "hours" ? amount : null,
      circles: draft.entered === "circles" ? amount : null,
      tank_fill_l: draft.kind === "fertigation" ? tank.wire : null,
      notes: draft.notes.trim() === "" ? null : draft.notes.trim(),
      done_by_worker_id: draft.doneBy,
      products: lines,
    },
    errors: {},
  }
}

function PreviewRow({ label, value, tag }: { label: string; value: string; tag?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-line py-1.5 text-[13px] last:border-b-0">
      <span className="text-mut">{label}</span>
      <span className="flex items-center gap-2 text-end font-semibold">
        {tag}
        <span dir="auto">{value}</span>
      </span>
    </div>
  )
}

/** What the server works out, labelled as the server labels it (calibrated, estimated...). */
function Preview({ calc, kind }: { calc: PivotLogCalc; kind: PivotLogKind }) {
  const { t } = useTranslation()
  const num = useNumber()
  const enteredTag = (field: "hours" | "circles") =>
    calc.entered === field ? <Tag kind="entered" /> : <Tag kind={calc[field] === null ? "not_enough_data" : "calculated"} />
  const npk = (n: string | null, p: string | null, k: string | null) =>
    `${num(n, 1)} · ${num(p, 1)} · ${num(k, 1)} ${UNIT_KG_HA}`
  return (
    <div className="flex flex-col gap-1">
      <PreviewRow label={t("pivots.logs.hours")} value={calc.hours === null ? t("pivots.notEnoughData") : `${num(calc.hours, 2)} ${UNIT_HOURS}`} tag={enteredTag("hours")} />
      <PreviewRow label={t("pivots.logs.circles")} value={calc.circles === null ? t("pivots.notEnoughData") : num(calc.circles, 2)} tag={enteredTag("circles")} />
      <PreviewRow
        label={t("pivots.logs.hoursPerCircle")}
        value={calc.hours_per_circle_used === null ? t("pivots.notEnoughData") : `${num(calc.hours_per_circle_used, 2)} ${UNIT_HOURS}`}
        tag={<Tag kind={calc.hours_label} />}
      />
      <PreviewRow
        label={t("pivots.logs.mm")}
        value={calc.mm_applied === null ? t("pivots.notEnoughData") : `${num(calc.mm_applied, 1)} ${UNIT_MM}`}
        tag={<Tag kind={calc.mm_label} />}
      />
      {kind === "fertigation"
        ? calc.products.map((row) => (
            <div key={row.product_id} className="rounded-xl bg-bg px-3 py-2">
              <p className="text-[13px] font-semibold" dir="auto">
                {row.product_name}
              </p>
              <PreviewRow
                label={t("pivots.logs.concentration")}
                value={row.concentration_g_l === null ? t("pivots.notEnoughData") : `${num(row.concentration_g_l, 2)} ${UNIT_G_L}`}
                tag={<Tag kind={row.concentration_label} />}
              />
              <PreviewRow
                label={t("pivots.logs.npkPerHa")}
                value={row.nutrients_label === "not_enough_data" ? t("pivots.notEnoughData") : npk(row.n_kg_ha, row.p2o5_kg_ha, row.k2o_kg_ha)}
                tag={<Tag kind={row.nutrients_label} />}
              />
              {row.unit === "l" && row.concentration_label === "not_enough_data" ? (
                <p className="text-[12px] text-mut">{t("pivots.logs.needsDensity")}</p>
              ) : null}
            </div>
          ))
        : null}
      {kind === "fertigation" ? (
        <>
          <PreviewRow
            label={
              calc.nutrients.area_ha === null
                ? t("pivots.logs.npkPerHa")
                : t("pivots.logs.npkTotal", { area: num(calc.nutrients.area_ha, 2), unit: UNIT_HA })
            }
            value={calc.nutrients.label === "not_enough_data" ? t("pivots.notEnoughData") : npk(calc.nutrients.n_kg_ha, calc.nutrients.p2o5_kg_ha, calc.nutrients.k2o_kg_ha)}
            tag={<Tag kind={calc.nutrients.label} />}
          />
          {calc.nutrients.area_ha === null ? (
            <p className="text-[12px] text-mut">{t("pivots.logs.needsNetArea")}</p>
          ) : null}
        </>
      ) : null}
    </div>
  )
}

/** Add or edit a pivot log: first Irrigation or Fertigation, then the run; a live server preview. */
export function PivotLogSheet({
  blockId,
  pivot,
  log,
  open,
  onClose,
}: {
  blockId: string
  pivot: Pivot
  log: PivotLog | null
  open: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { currentFarmId } = useAuth()
  const farmId = currentFarmId ?? ""
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<{ timezone: string }>(`/v1/farms/${farmId}`),
    enabled: farmId !== "",
  })
  const today = farmQuery.data !== undefined ? farmToday(farmQuery.data.timezone) : new Date().toISOString().slice(0, 10)
  const [draft, setDraft] = useState<Draft>(() => draftFrom(log, pivot, today))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const productsQuery = useQuery({
    queryKey: ["products", farmId],
    queryFn: () => apiGet<ProductList>(`/v1/farms/${farmId}/products`),
    enabled: open && farmId !== "" && draft.kind === "fertigation",
  })
  const usable = useMemo(
    () => (productsQuery.data?.products ?? []).filter((product) => logUnit(product) !== null),
    [productsQuery.data],
  )
  const built = buildBody(draft, usable)
  const previewBody = useDebounced(built.body === null ? null : JSON.stringify({ ...built.body, done_by_worker_id: undefined }), 400)
  const previewQuery = useQuery({
    queryKey: ["pivot", blockId, "log-preview", previewBody],
    queryFn: () => apiSend<PivotLogCalc>("POST", `${pivotPath(blockId)}/logs/preview`, JSON.parse(previewBody ?? "{}")),
    enabled: previewBody !== null,
    retry: false,
  })

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((current) => ({ ...current, [key]: value }))
  const setRow = (key: string, change: Partial<ProductRow>) =>
    setDraft((current) => ({ ...current, rows: current.rows.map((row) => (row.key === key ? { ...row, ...change } : row)) }))

  async function save() {
    setGeneral(null)
    if (built.body === null) {
      setErrors(built.errors)
      return
    }
    setErrors({})
    setBusy(true)
    try {
      if (log === null) {
        await apiSend<PivotLog>("POST", `${pivotPath(blockId)}/logs`, built.body)
      } else {
        await apiSend<PivotLog>("PATCH", `${pivotPath(blockId)}/logs/${log.id}`, built.body, { "If-Match": String(log.version) })
      }
      await queryClient.invalidateQueries({ queryKey: pivotKey(blockId) })
      onClose()
    } catch (caught) {
      const messages = errorMessages(caught)
      setErrors(messages.fields)
      setGeneral(messages.general)
    } finally {
      setBusy(false)
    }
  }

  const title = log !== null ? t("pivots.logs.editTitle") : t("pivots.logs.addTitle")
  const productsDenied = productsQuery.error instanceof ApiError && productsQuery.error.status === 403

  return (
    <Drawer
      open={open}
      onOpenChange={(next) => (next ? null : onClose())}
      crumb={pivot.name}
      title={title}
      sub={draft.kind === null ? t("pivots.logs.chooseKind") : t(`pivots.logs.kind.${draft.kind}`)}
      footer={
        draft.kind === null ? null : (
          <div className="flex flex-col gap-2">
            <FormError message={general} />
            <div className="flex justify-end gap-2">
              <button type="button" className={outlineButton} onClick={onClose}>
                {t("journal.cancel")}
              </button>
              <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
                {busy ? t("pivots.saving") : t("pivots.save")}
              </button>
            </div>
          </div>
        )
      }
    >
      {draft.kind === null ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {(["irrigation", "fertigation"] as const).map((kind) => (
            <button
              key={kind}
              type="button"
              className={cn(cardClass, "min-h-24 text-start hover:border-pri")}
              onClick={() => set("kind", kind)}
            >
              <span className="block text-[15px] font-bold">{t(`pivots.logs.kind.${kind}`)}</span>
              <span className="mt-1 block text-[12px] text-mut">{t(`pivots.logs.kindHint.${kind}`)}</span>
            </button>
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-3 pb-2">
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("pivots.logs.date")} error={errors.date}>
              <DateInput className={inputClass} value={draft.date} onChange={(event) => set("date", event.target.value)} />
            </Field>
            <Field label={t("pivots.logs.start")} tag="optional">
              <input className={inputClass} type="time" value={draft.time} onChange={(event) => set("time", event.target.value)} />
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("pivots.logs.speed")} unit={UNIT_PERCENT} error={errors.speed_pct}>
              <input className={inputClass} inputMode="numeric" value={draft.speed} onChange={(event) => set("speed", event.target.value)} />
            </Field>
            <Field label={t("pivots.logs.direction")}>
              <select className={inputClass} value={draft.direction} onChange={(event) => set("direction", event.target.value as PivotDirection)}>
                <option value="forward">{t("pivots.direction.forward")}</option>
                <option value="reverse">{t("pivots.direction.reverse")}</option>
              </select>
            </Field>
          </div>
          <div>
            <p className="mb-1.5 text-[13px] font-semibold">{t("pivots.logs.enter")}</p>
            <div className="mb-2 grid grid-cols-2 gap-2" role="radiogroup">
              {(["hours", "circles"] as const).map((field) => (
                <button
                  key={field}
                  type="button"
                  role="radio"
                  aria-checked={draft.entered === field}
                  className={cn(
                    "min-h-11 rounded-full border px-3 text-[13px] font-semibold",
                    draft.entered === field ? "border-pri bg-mint text-pri" : "border-line bg-white",
                  )}
                  onClick={() => set("entered", field)}
                >
                  {t(`pivots.logs.${field}`)}
                </button>
              ))}
            </div>
            <Field
              label={draft.entered === "hours" ? t("pivots.logs.hours") : t("pivots.logs.circles")}
              unit={draft.entered === "hours" ? UNIT_HOURS : undefined}
              error={errors.amount ?? errors.hours ?? errors.circles}
            >
              <input className={inputClass} inputMode="decimal" value={draft.amount} onChange={(event) => set("amount", event.target.value)} />
            </Field>
          </div>
          {draft.kind === "fertigation" ? (
            <>
              <Field label={t("pivots.logs.tank")} unit={UNIT_L} tag="optional" error={errors.tank_fill_l}>
                <input className={inputClass} inputMode="decimal" value={draft.tank} onChange={(event) => set("tank", event.target.value)} />
              </Field>
              <div>
                <p className="mb-1.5 text-[13px] font-semibold">{t("pivots.logs.products")}</p>
                {productsQuery.isPending ? <p className="text-[13px] text-mut">{t("common.loading")}</p> : null}
                {productsDenied ? <p className="text-[13px] text-mut">{t("pivots.logs.productsDenied")}</p> : null}
                {productsQuery.isError && !productsDenied ? (
                  <button type="button" className="min-h-11 text-[13px] text-pri underline" onClick={() => void productsQuery.refetch()}>
                    {t("common.retry")}
                  </button>
                ) : null}
                {productsQuery.isSuccess && usable.length === 0 ? (
                  <p className="text-[13px] text-mut">{t("pivots.logs.noProducts")}</p>
                ) : null}
                {productsQuery.isSuccess && usable.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {draft.rows.map((row, index) => {
                      const unit = logUnit(usable.find((product) => product.id === row.product_id))
                      return (
                        <div key={row.key} className="grid grid-cols-[minmax(0,1fr)_7rem_auto] items-start gap-2">
                          <Field label={t("pivots.logs.product")} error={errors[`products.${index}.product_id`] ?? errors[`products.${index}.unit`]}>
                            <select className={inputClass} value={row.product_id} onChange={(event) => setRow(row.key, { product_id: event.target.value })}>
                              <option value="">{t("pivots.logs.pickProduct")}</option>
                              {usable.map((product) => (
                                <option key={product.id} value={product.id}>
                                  {product.name}
                                </option>
                              ))}
                            </select>
                          </Field>
                          <Field
                            label={t("pivots.logs.quantity")}
                            unit={unit === null ? undefined : unit === "kg" ? "kg" : UNIT_L}
                            error={errors[`products.${index}.quantity`]}
                          >
                            <input className={inputClass} inputMode="decimal" value={row.quantity} onChange={(event) => setRow(row.key, { quantity: event.target.value })} />
                          </Field>
                          <button
                            type="button"
                            className="mt-6 inline-flex h-11 w-11 items-center justify-center rounded-full text-mut hover:bg-bg disabled:opacity-40"
                            aria-label={t("pivots.logs.removeProduct")}
                            disabled={draft.rows.length === 1}
                            onClick={() => set("rows", draft.rows.filter((item) => item.key !== row.key))}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      )
                    })}
                    <button
                      type="button"
                      className={cn(outlineButton, "self-start gap-1")}
                      disabled={draft.rows.length >= 20}
                      onClick={() => set("rows", [...draft.rows, newRow()])}
                    >
                      <Plus className="h-4 w-4" />
                      {t("pivots.logs.addProduct")}
                    </button>
                  </div>
                ) : null}
              </div>
            </>
          ) : null}
          <Field label={t("pivots.logs.notes")} tag="optional">
            <textarea
              className={cn(inputClass, "h-20 py-2")}
              maxLength={2000}
              value={draft.notes}
              onChange={(event) => set("notes", event.target.value)}
            />
          </Field>
          <DoneByField value={draft.doneBy} onChange={(value) => set("doneBy", value)} />
          <section className="rounded-2xl border border-line bg-white p-3" aria-live="polite">
            <h2 className="mb-1 text-[13px] font-bold">{t("pivots.logs.preview")}</h2>
            {built.body === null ? <p className="text-[12px] text-mut">{t("pivots.logs.previewHint")}</p> : null}
            {built.body !== null && previewQuery.isFetching && previewQuery.data === undefined ? (
              <p className="text-[12px] text-mut">{t("common.loading")}</p>
            ) : null}
            {built.body !== null && previewQuery.isError ? (
              <p className="text-[12px] text-[#B42318]">{t(errorMessages(previewQuery.error).general ?? "pivots.logs.previewError")}</p>
            ) : null}
            {built.body !== null && previewQuery.data !== undefined ? <Preview calc={previewQuery.data} kind={draft.kind} /> : null}
          </section>
        </div>
      )}
    </Drawer>
  )
}
