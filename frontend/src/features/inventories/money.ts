import { formatNumber } from "../../lib/format"

function toNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined) return null
  const parsed = Number(value)
  return Number.isNaN(parsed) ? null : parsed
}

/** A DZD total: grouped thousands, no decimals, Western digits. */
export function money(value: string | number | null | undefined, lang: string): string {
  return formatNumber(toNumber(value), 0, lang)
}

/** A unit price: grouped thousands, two decimals. */
export function unitPrice(value: string | number | null | undefined, lang: string): string {
  return formatNumber(toNumber(value), 2, lang)
}

/** A stock quantity: up to three decimals, trailing zeros trimmed. */
export function amount(value: string | number | null | undefined, lang: string): string {
  const parsed = toNumber(value)
  if (parsed === null) return "—"
  return new Intl.NumberFormat(`${lang}-u-nu-latn`, { maximumFractionDigits: 3 }).format(parsed)
}

/** An amount, or "Hidden" when the server hid it for this person (D-124). */
export function shownMoney(
  owner: object | null | undefined,
  value: string | number | null | undefined,
  lang: string,
  t: (key: string) => string,
  digits: 0 | 2 = 0,
): string {
  const hidden =
    owner !== null && owner !== undefined && (owner as { money_hidden?: unknown }).money_hidden === true
  if ((value === null || value === undefined) && hidden) return t("access.hidden")
  return digits === 2 ? unitPrice(value, lang) : money(value, lang)
}
