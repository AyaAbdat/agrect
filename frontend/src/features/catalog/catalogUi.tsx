import { Minus, Package, Plus } from "lucide-react"
import { useTranslation } from "react-i18next"
import { useAuthImage } from "../../lib/useAuthImage"
import { decimalInput, isDecimal, wireDecimal } from "../weather/format"
import { FieldError, FieldLabel } from "../weather/ui"

/** The product's picture when AGRECT holds one, else a neutral box; never a link to a maker's site. */
export function ProductPhoto({ id, hasImage, size }: { id: string; hasImage: boolean; size: "card" | "sheet" }) {
  const url = useAuthImage(hasImage ? `/v1/catalog/products/${id}/image` : null)
  const box = size === "card" ? "size-14" : "size-24"
  return (
    <span
      className={`flex ${box} shrink-0 items-center justify-center overflow-hidden rounded-xl bg-[#F3F5F3] text-[#9CA3AF]`}
    >
      {url === null ? (
        <Package className={size === "card" ? "size-6" : "size-9"} aria-hidden="true" />
      ) : (
        <img src={url} alt="" className="size-full object-contain" />
      )}
    </span>
  )
}

export function FilterChip({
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
      className={`inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold ${
        selected ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white text-text"
      }`}
    >
      {children}
    </button>
  )
}

/** Shown next to a value its source could not read with certainty. */
export function CheckLabelTag() {
  const { t } = useTranslation()
  return (
    <span className="inline-block rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">
      {t("catalog.checkLabel")}
    </span>
  )
}

const stepBtn =
  "flex size-12 shrink-0 items-center justify-center rounded-xl border border-[#C7D2C9] bg-white disabled:opacity-40"

/** A quantity with 48 px minus and plus buttons; any decimal can be typed. */
export function QuantityStepper({
  label,
  value,
  onChange,
  min,
  error,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  min: number
  error: string | undefined
}) {
  const { t } = useTranslation()
  const current = isDecimal(value) ? Number(wireDecimal(value)) : 0
  const step = (by: number) => {
    const next = Math.max(min, Number((current + by).toFixed(6)))
    onChange(decimalInput(String(next)))
  }
  return (
    <div role="group" aria-label={label}>
      <FieldLabel label={label} tag="required" />
      <div className="flex items-center gap-2" dir="ltr">
        <button
          type="button"
          className={stepBtn}
          aria-label={t("catalog.less")}
          disabled={current <= min}
          onClick={() => step(-1)}
        >
          <Minus className="size-5" aria-hidden="true" />
        </button>
        <input
          className="h-12 w-full min-w-0 rounded-xl border border-[#C7D2C9] bg-white px-3 text-center text-[18px] font-bold outline-none focus:ring-2 focus:ring-mint"
          inputMode="decimal"
          lang="en"
          aria-label={label}
          aria-invalid={error !== undefined}
          value={value}
          onChange={(change) => onChange(change.target.value)}
        />
        <button type="button" className={stepBtn} aria-label={t("catalog.more")} onClick={() => step(1)}>
          <Plus className="size-5" aria-hidden="true" />
        </button>
      </div>
      <FieldError message={error} />
    </div>
  )
}
