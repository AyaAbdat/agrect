import { useQueryClient } from "@tanstack/react-query"
import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiGet, apiSend } from "../../lib/api"
import { inventoryErrorState } from "../inventories/errors"
import type { Stock, StockItem } from "../inventories/types"
import { decimalInput, isDecimal, wireDecimal } from "../weather/format"
import { FieldError } from "../weather/ui"
import { QuantityStepper } from "./catalogUi"

function localToday(): string {
  const now = new Date()
  const two = (value: number) => String(value).padStart(2, "0")
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`
}

/** What is really on the shelf: saved as an adjustment of the difference, so the history stays. */
export function StockCountDrawer({
  farmId,
  item,
  onClose,
}: {
  farmId: string
  item: StockItem
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [quantity, setQuantity] = useState(decimalInput(item.on_hand))
  const [error, setError] = useState<string | undefined>(undefined)
  const [saving, setSaving] = useState(false)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!isDecimal(quantity) || Number(wireDecimal(quantity)) < 0) {
      setError("catalog.stock.countError")
      return
    }
    setError(undefined)
    setSaving(true)
    try {
      // The stock may have moved since the page opened: compare with what the server holds now.
      const stock = await apiGet<Stock>(`/v1/farms/${farmId}/stock`)
      const onHand = stock.items.find((row) => row.product_id === item.product_id)?.on_hand ?? "0"
      const difference = Number((Number(wireDecimal(quantity)) - Number(onHand)).toFixed(6))
      if (difference !== 0) {
        await apiSend("POST", `/v1/farms/${farmId}/stock-moves`, {
          product_id: item.product_id,
          date: localToday(),
          qty: String(difference),
          kind: "adjustment",
          note: t("catalog.stock.countNote"),
        })
      }
      for (const key of ["stock", "stock-moves", "alerts"]) {
        void queryClient.invalidateQueries({ queryKey: [key, farmId] })
      }
      onClose()
    } catch (caught) {
      setSaving(false)
      const parsed = inventoryErrorState(caught)
      setError(Object.values(parsed.fields)[0] ?? parsed.form ?? "inventories.errors.save")
    }
  }

  return (
    <Drawer
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      crumb={t("catalog.stock.title")}
      title={item.product_name}
      sub={t("catalog.stock.countSub")}
    >
      <form className="flex flex-col gap-4" onSubmit={(event) => void onSubmit(event)}>
        <QuantityStepper
          label={t("catalog.stock.countLabel", { unit: t(`journal.units.${item.unit}`) })}
          value={quantity}
          onChange={setQuantity}
          min={0}
          error={undefined}
        />
        <FieldError message={error} />
        <button
          type="submit"
          className="min-h-12 rounded-full bg-pri px-4 text-[14px] font-semibold text-white disabled:opacity-60"
          disabled={saving}
        >
          {t("journal.save")}
        </button>
      </form>
    </Drawer>
  )
}
