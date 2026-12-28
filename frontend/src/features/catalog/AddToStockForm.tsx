import { useQueryClient } from "@tanstack/react-query"
import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { seesMoney } from "../../lib/access"
import { apiSend } from "../../lib/api"
import { activeLang } from "../blocks/types"
import { inventoryErrorState } from "../inventories/errors"
import { amount } from "../inventories/money"
import type { Product, ProductUnit } from "../journal/types"
import { isDecimal, wireDecimal } from "../weather/format"
import { FieldError, FieldLabel, fieldClass } from "../weather/ui"
import { FilterChip, QuantityStepper } from "./catalogUi"
import { packUnit, unitFamily, type CatalogProductDetail, type FromCatalogResult } from "./types"

const UNITS: ProductUnit[] = ["kg", "g", "l", "ml", "unit"]
const LOOSE = "loose"

/** Quantity, pack and (with the inputs switch) price of a catalogue product added to the stock. */
export function AddToStockForm({
  formId,
  farmId,
  product,
  linked,
  onSaving,
  onSaved,
}: {
  formId: string
  farmId: string
  product: CatalogProductDetail
  /** The farm's product already made from this catalogue row. */
  linked: Product | null
  onSaving: (saving: boolean) => void
  onSaved: (result: FromCatalogResult) => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { access } = useAuth()
  const queryClient = useQueryClient()
  const units = linked === null ? UNITS : unitFamily(linked.unit)
  const packs = product.packaging.flatMap((pack) => {
    const unit = packUnit(pack.unit)
    return unit !== null && units.includes(unit) ? [{ size: pack.size, unit }] : []
  })
  const [pack, setPack] = useState(packs.length > 0 ? "0" : LOOSE)
  const [quantity, setQuantity] = useState("1")
  const [looseUnit, setLooseUnit] = useState<ProductUnit | "">(
    // Never guessed: without a pack size or an earlier entry, the person chooses.
    packs[0]?.unit ?? linked?.unit ?? "",
  )
  const [price, setPrice] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  const chosen = pack === LOOSE ? null : packs[Number(pack)]
  const unit = chosen?.unit ?? looseUnit
  const total =
    chosen !== null && isDecimal(quantity)
      ? Number((Number(wireDecimal(quantity)) * Number(chosen.size)).toFixed(6))
      : null

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!isDecimal(quantity) || Number(wireDecimal(quantity)) <= 0) {
      next.quantity = "inventories.errors.quantity"
    }
    if (unit === "") next.unit = "catalog.add.unitError"
    const wirePrice = wireDecimal(price)
    if (wirePrice !== null && (!isDecimal(price) || Number(wirePrice) <= 0)) {
      next.unit_price_dzd = "inventories.errors.price"
    }
    setErrors(next)
    setFormError(null)
    if (Object.keys(next).length > 0) return
    onSaving(true)
    try {
      const result = await apiSend<FromCatalogResult>("POST", `/v1/farms/${farmId}/stock/from-catalog`, {
        catalog_product_id: product.id,
        quantity: wireDecimal(quantity),
        unit,
        pack_size: chosen?.size ?? null,
        ...(wirePrice === null ? {} : { unit_price_dzd: wirePrice }),
      })
      for (const key of ["products", "stock", "stock-moves", "prices", "alerts"]) {
        void queryClient.invalidateQueries({ queryKey: [key, farmId] })
      }
      onSaving(false)
      onSaved(result)
    } catch (error) {
      onSaving(false)
      const { name, ...fields } = inventoryErrorState(error).fields
      setErrors(fields)
      setFormError(name ?? inventoryErrorState(error).form)
    }
  }

  return (
    <form id={formId} className="flex flex-col gap-4" onSubmit={(event) => void onSubmit(event)}>
      {packs.length > 0 ? (
        <fieldset>
          <legend className="mb-1.5 text-[13px] font-semibold">{t("catalog.add.pack")}</legend>
          <div className="flex flex-wrap gap-2">
            {packs.map((row, index) => (
              <FilterChip
                key={`${row.size}-${row.unit}-${index}`}
                selected={pack === String(index)}
                onClick={() => setPack(String(index))}
              >
                {`${amount(row.size, lang)} ${t(`journal.units.${row.unit}`)}`}
              </FilterChip>
            ))}
            <FilterChip selected={pack === LOOSE} onClick={() => setPack(LOOSE)}>
              {t("catalog.add.loose")}
            </FilterChip>
          </div>
        </fieldset>
      ) : null}
      <QuantityStepper
        label={chosen === null ? t("catalog.add.quantity") : t("catalog.add.packs")}
        value={quantity}
        onChange={setQuantity}
        min={0}
        error={errors.quantity}
      />
      {chosen === null ? (
        <label className="block">
          <FieldLabel label={t("catalog.add.unit")} tag="required" />
          <select
            className={`${fieldClass} min-h-11 text-[16px] sm:text-[13px]`}
            value={looseUnit}
            onChange={(change) => setLooseUnit(change.target.value as ProductUnit)}
          >
            {looseUnit === "" ? <option value="">{t("catalog.add.chooseUnit")}</option> : null}
            {units.map((row) => (
              <option key={row} value={row}>
                {t(`journal.units.${row}`)}
              </option>
            ))}
          </select>
        </label>
      ) : total !== null ? (
        <p className="text-[13px] text-mut">
          {t("catalog.add.total", { amount: `${amount(total, lang)} ${t(`journal.units.${unit}`)}` })}
        </p>
      ) : null}
      <FieldError message={errors.unit} />
      {seesMoney(access, "inputs") ? (
        <label className="block">
          <FieldLabel
            label={t("catalog.add.price", { unit: unit === "" ? "…" : t(`journal.units.${unit}`) })}
            tag="optional"
          />
          <input
            className={`${fieldClass} min-h-11 text-[16px] sm:text-[13px]`}
            inputMode="decimal"
            dir="ltr"
            lang="en"
            value={price}
            aria-invalid={errors.unit_price_dzd !== undefined}
            onChange={(change) => setPrice(change.target.value)}
          />
          <FieldError message={errors.unit_price_dzd} />
        </label>
      ) : null}
      {formError !== null ? <FieldError message={formError} /> : null}
    </form>
  )
}
