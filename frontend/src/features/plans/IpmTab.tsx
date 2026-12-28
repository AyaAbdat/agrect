import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { Drawer } from "../../components/Drawer"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import type { BlockListItem } from "../blocks/types"
import type { ProductList } from "../journal/types"
import { STATUS_PILL, type TrapStatus } from "../pests/types"
import { asNumber, decimalInput, formatMediumDate, isDecimal, wireDecimal } from "../weather/format"
import { ChoiceChip, FieldError, FieldLabel, LoadError, PageSkeleton, cardClass, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import { DeviationsCard } from "./DeviationsCard"
import { normalizeDeviations, type PlanDeviationsResponse } from "./types"
import { IfCanAdd } from "../../components/IfCanAdd"

type Kind = "pest" | "disease"
type Entry = {
  id: string
  name: string
  kind: Kind
  recognition: string | null
  trigger: string | null
  step1: string | null
  step2: string | null
  step3: string | null
  beneficials: string | null
  products: { product_id: string; name: string; unit: string; on_hand: string | null }[]
  budget_dzd: string | null
  reviewed_on: string | null
  traps: { id: string; name: string; status: TrapStatus; latest_count: number | null }[]
  updated_at: string
  version: number
}
const TEXTS = ["recognition", "trigger", "step1", "step2", "step3", "beneficials"] as const
type TextKey = (typeof TEXTS)[number]

function Cell({ value }: { value: string | null }) {
  return <p className="whitespace-pre-line">{value ?? "—"}</p>
}

export function IpmTab({
  farmId,
  block,
  today,
  lang,
}: {
  farmId: string
  block: BlockListItem | null
  today: string
  lang: string
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const blockId = block?.id ?? null
  const [editing, setEditing] = useState<Entry | null>(null)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState("")
  const [kind, setKind] = useState<Kind>("pest")
  const [texts, setTexts] = useState<Record<TextKey, string>>({
    recognition: "", trigger: "", step1: "", step2: "", step3: "", beneficials: "",
  })
  const [productIds, setProductIds] = useState<string[]>([])
  const [budget, setBudget] = useState("")
  const [reason, setReason] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})

  const listQuery = useQuery({
    queryKey: ["ipm", blockId],
    queryFn: () => apiGet<{ entries: Entry[] }>(`/v1/blocks/${blockId}/ipm`),
    enabled: blockId !== null,
  })
  const deviationsQuery = useQuery({
    queryKey: ["ipm-deviations", blockId],
    queryFn: () => apiGet<PlanDeviationsResponse>(`/v1/blocks/${blockId}/ipm/deviations`),
    enabled: blockId !== null,
  })
  const productsQuery = useQuery({
    queryKey: ["products", farmId],
    queryFn: () => apiGet<ProductList>(`/v1/farms/${farmId}/products`),
  })

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["ipm", blockId] })
    void queryClient.invalidateQueries({ queryKey: ["ipm-deviations", blockId] })
  }

  function openEditor(item: Entry | null) {
    setEditing(item)
    setName(item?.name ?? "")
    setKind(item?.kind ?? "pest")
    setTexts({
      recognition: item?.recognition ?? "",
      trigger: item?.trigger ?? "",
      step1: item?.step1 ?? "",
      step2: item?.step2 ?? "",
      step3: item?.step3 ?? "",
      beneficials: item?.beneficials ?? "",
    })
    setProductIds(item?.products.map((p) => p.product_id) ?? [])
    setBudget(decimalInput(item?.budget_dzd))
    setReason("")
    setErrors({})
    setOpen(true)
  }

  async function save() {
    const found: Record<string, string> = {}
    if (name.trim() === "") found.name = "ipm.name_required"
    if (budget.trim() !== "" && !isDecimal(budget)) found.budget_dzd = "pests.errors.number"
    if (editing !== null && reason.trim() === "") found.reason = "plans.errors.reasonRequired"
    setErrors(found)
    if (Object.keys(found).length > 0 || blockId === null) return
    const body = {
      name: name.trim(),
      kind,
      ...Object.fromEntries(TEXTS.map((key) => [key, texts[key].trim() === "" ? null : texts[key].trim()])),
      product_ids: productIds,
      budget_dzd: budget.trim() === "" ? null : wireDecimal(budget),
    }
    try {
      if (editing === null) {
        await apiSend("POST", `/v1/blocks/${blockId}/ipm`, body)
      } else {
        await apiSend("PATCH", `/v1/blocks/${blockId}/ipm/${editing.id}`, { ...body, reason: reason.trim() }, {
          "If-Match": String(editing.version),
        })
      }
      setOpen(false)
      refresh()
    } catch (err: unknown) {
      if (err instanceof ApiError && err.fields !== undefined && err.fields !== null) {
        setErrors(err.fields as Record<string, string>)
      } else {
        setErrors({ form: err instanceof ApiError && err.status === 409 ? "pests.errors.conflict" : "plans.errors.save" })
      }
    }
  }

  async function markReviewed(item: Entry) {
    if (blockId === null) return
    await apiSend("PATCH", `/v1/blocks/${blockId}/ipm/${item.id}`, { reviewed_on: today }, {
      "If-Match": String(item.version),
    })
    refresh()
  }

  async function remove() {
    if (editing === null || blockId === null) return
    try {
      await apiSend("DELETE", `/v1/blocks/${blockId}/ipm/${editing.id}`, undefined, {
        "If-Match": String(editing.version),
      })
      setOpen(false)
      refresh()
    } catch {
      setErrors({ form: "plans.errors.save" })
    }
  }

  if (block === null) {
    return <section className={`${cardClass} py-8 text-center text-mut`}>{t("plans.chooseBlock")}</section>
  }
  if (listQuery.isPending) return <PageSkeleton />
  if (listQuery.isError) return <LoadError onRetry={refresh} />
  const entries = listQuery.data.entries
  const products = productsQuery.data?.products ?? []
  const num = (value: string | null, digits = 2) => (value === null ? "—" : formatNumber(asNumber(value), digits, lang))

  return (
    <div className="flex flex-col gap-4">
      <section className="rounded-2xl bg-[#D8F3DC] px-4 py-3">
        <p className="font-bold text-pri">{t("plans.ipm.bannerTitle")}</p>
        <p className="text-[13px] text-pri">{t("plans.ipm.bannerText")}</p>
      </section>
      <section className={cardClass}>
        <div className="mb-3 flex items-start justify-between">
          <div>
            <h2 className="text-[16px] font-bold">{t("plans.ipm.title")}</h2>
            <p className="text-[13px] text-mut">{t("plans.ipm.sub")}</p>
          </div>
          {entries.length > 0 ? (
            <IfCanAdd part="pests_spraying">
              <button type="button" className={primaryBtn} onClick={() => openEditor(null)}>
                {t("plans.ipm.add")}
              </button>
            </IfCanAdd>
          ) : null}
        </div>
        {entries.length === 0 ? (
          <div className="flex flex-col items-center gap-3 py-8">
            <p className="font-semibold">{t("plans.ipm.empty")}</p>
            <IfCanAdd part="pests_spraying">
              <button type="button" className={primaryBtn} onClick={() => openEditor(null)}>
                {t("plans.ipm.add")}
              </button>
            </IfCanAdd>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px] text-[13px]">
              <thead className="text-[11px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 pe-3 text-start">{t("plans.ipm.cols.name")}</th>
                  <th className="py-2 pe-3 text-start">{t("plans.ipm.cols.trigger")}</th>
                  <th className="py-2 pe-3 text-start">{t("plans.ipm.cols.steps")}</th>
                  <th className="py-2 pe-3 text-start">{t("plans.ipm.cols.beneficials")}</th>
                  <th className="py-2 pe-3 text-start">{t("plans.ipm.cols.products")}</th>
                  <th className="py-2 text-start">{t("plans.ipm.cols.stock")}</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((item) => (
                  <tr key={item.id} className="border-b border-line align-top last:border-b-0">
                    <td className="py-2.5 pe-3">
                      <button type="button" className="font-semibold text-pri hover:underline" onClick={() => openEditor(item)}>
                        {item.name}
                      </button>
                      <p className="text-[12px] text-mut">{t(`plans.ipm.kinds.${item.kind}`)}</p>
                      {item.recognition !== null ? <p className="mt-1 text-[12px] text-mut whitespace-pre-line">{item.recognition}</p> : null}
                      <p className="mt-1 text-[11px] text-mut">
                        {item.reviewed_on === null
                          ? t("plans.ipm.notReviewed")
                          : t("plans.ipm.reviewedOn", { date: formatMediumDate(item.reviewed_on, lang) })}{" "}
                        <button type="button" className="font-semibold text-pri" onClick={() => void markReviewed(item)}>
                          {t("plans.ipm.markReviewed")}
                        </button>
                      </p>
                    </td>
                    <td className="py-2.5 pe-3">
                      <Cell value={item.trigger} />
                      {item.traps.map((trap) => (
                        <Link
                          key={trap.id}
                          to={`/blocks/${block.id}/pests/traps/${trap.id}`}
                          className={`mt-1 me-1 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${STATUS_PILL[trap.status]}`}
                        >
                          {trap.name} · {trap.latest_count ?? "—"}
                        </Link>
                      ))}
                    </td>
                    <td className="py-2.5 pe-3">
                      <ol className="flex flex-col gap-1">
                        {(["step1", "step2", "step3"] as const).map((key, index) => (
                          <li key={key}>
                            <span className="font-semibold">{index + 1}.</span> {item[key] ?? "—"}
                          </li>
                        ))}
                      </ol>
                    </td>
                    <td className="py-2.5 pe-3"><Cell value={item.beneficials} /></td>
                    <td className="py-2.5 pe-3">
                      {item.products.length === 0 ? "—" : item.products.map((p) => <p key={p.product_id}>{p.name}</p>)}
                      {item.budget_dzd !== null ? (
                        <p className="mt-1 text-[12px] text-mut">{t("plans.ipm.budgetLine", { value: num(item.budget_dzd, 0) })}</p>
                      ) : null}
                    </td>
                    <td className="py-2.5">
                      {item.products.length === 0
                        ? "—"
                        : item.products.map((p) => (
                            <p key={p.product_id} dir="ltr" className="text-start">
                              {num(p.on_hand)} {t(`journal.units.${p.unit}`, { defaultValue: p.unit })}
                            </p>
                          ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
        crumb={t("plans.ipm.title")}
        title={editing === null ? t("plans.ipm.add") : editing.name}
      >
        <div className="flex flex-col gap-4">
          <div>
            <FieldLabel label={t("plans.ipm.cols.name")} tag="required" />
            <input className={fieldClass} value={name} onChange={(e) => setName(e.target.value)} />
            <p className="mt-1 text-[11px] text-mut">{t("plans.ipm.nameHint")}</p>
            <FieldError message={errors.name} />
          </div>
          <div className="flex gap-2">
            {(["pest", "disease"] as const).map((item) => (
              <ChoiceChip key={item} selected={kind === item} onClick={() => setKind(item)}>
                {t(`plans.ipm.kinds.${item}`)}
              </ChoiceChip>
            ))}
          </div>
          {TEXTS.map((key) => (
            <div key={key}>
              <FieldLabel label={t(`plans.ipm.fields.${key}`)} tag="optional" />
              <textarea
                className={`${fieldClass} min-h-[64px] py-2`}
                value={texts[key]}
                onChange={(e) => setTexts({ ...texts, [key]: e.target.value })}
              />
            </div>
          ))}
          <div>
            <FieldLabel label={t("plans.ipm.cols.products")} tag="optional" />
            {products.length === 0 ? (
              <p className="text-[12px] text-mut">{t("plans.ipm.noProducts")}</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {products.map((product) => (
                  <ChoiceChip
                    key={product.id}
                    selected={productIds.includes(product.id)}
                    onClick={() =>
                      setProductIds(
                        productIds.includes(product.id)
                          ? productIds.filter((id) => id !== product.id)
                          : [...productIds, product.id],
                      )
                    }
                  >
                    {product.name}
                  </ChoiceChip>
                ))}
              </div>
            )}
            <FieldError message={errors.product_ids} />
          </div>
          <div>
            <FieldLabel label={t("plans.ipm.fields.budget")} tag="optional" />
            <input className={fieldClass} inputMode="decimal" dir="ltr" value={budget} onChange={(e) => setBudget(e.target.value)} />
            <FieldError message={errors.budget_dzd} />
          </div>
          {editing !== null ? (
            <div>
              <FieldLabel label={t("plans.cropPlan.edit.reason")} tag="required" />
              <input className={fieldClass} value={reason} onChange={(e) => setReason(e.target.value)} />
              <FieldError message={errors.reason} />
            </div>
          ) : null}
          <FieldError message={errors.form} />
          <div className="flex items-center justify-between gap-2">
            {editing !== null ? (
              <button type="button" className="text-[13px] font-semibold text-red" onClick={() => void remove()}>
                {t("plans.ipm.delete")}
              </button>
            ) : (
              <span />
            )}
            <div className="flex gap-2">
              <button type="button" className={outlineBtn} onClick={() => setOpen(false)}>
                {t("plans.cancel")}
              </button>
              <button type="button" className={primaryBtn} onClick={() => void save()}>
                {t("plans.save")}
              </button>
            </div>
          </div>
        </div>
      </Drawer>
    </div>
  )
}
