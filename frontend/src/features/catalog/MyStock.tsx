import { useQuery } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { useAuth } from "../../app/auth"
import { canAdd } from "../../lib/access"
import { apiGet } from "../../lib/api"
import { activeLang } from "../blocks/types"
import { amount } from "../inventories/money"
import type { Stock, StockItem } from "../inventories/types"
import { LoadError, PageSkeleton, cardClass } from "../weather/ui"
import { StockCountDrawer } from "./StockCountDrawer"
import { ExportButton } from "../exports/ExportButton"

export function MyStock({ farmId, onBrowse }: { farmId: string; onBrowse: () => void }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const { access } = useAuth()
  const [counting, setCounting] = useState<StockItem | null>(null)
  const query = useQuery({
    queryKey: ["stock", farmId],
    queryFn: () => apiGet<Stock>(`/v1/farms/${farmId}/stock`),
  })
  if (query.isLoading) return <PageSkeleton />
  if (query.isError || query.data === undefined) {
    return <LoadError onRetry={() => void query.refetch()} pending={query.isFetching} />
  }
  const editable = canAdd(access, "pests_spraying", "add_logs")
  const { items } = query.data
  if (items.length === 0) {
    return (
      <section className={`${cardClass} flex flex-col items-center gap-3 py-12 text-center`}>
        <p className="text-[16px] font-bold">{t("catalog.stock.emptyTitle")}</p>
        <p className="max-w-[420px] text-[13px] text-mut">{t("catalog.stock.emptyText")}</p>
        <button
          type="button"
          className="min-h-11 rounded-full bg-pri px-5 text-[13px] font-semibold text-white"
          onClick={onBrowse}
        >
          {t("catalog.pick")}
        </button>
      </section>
    )
  }
  return (
    <section className={cardClass}>
      <div className="mb-2 flex justify-end">
        <ExportButton template="stock" label={t("exports.stockButton")} />
      </div>
      <ul>
        {items.map((row) => {
          const quantity = (
            <span dir="ltr" className={`font-bold ${row.low === true ? "text-red" : ""}`}>
              {amount(row.on_hand, lang)} {t(`journal.units.${row.unit}`)}
            </span>
          )
          return (
            <li
              key={row.product_id}
              className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-b-0"
            >
              <span className="min-w-0">
                <span dir="auto" className="block text-[14px] font-semibold">
                  {row.product_name}
                </span>
                {row.low === true ? (
                  <span className="text-[12px] font-semibold text-red">{t("inventories.stock.lowBadge")}</span>
                ) : null}
              </span>
              {editable ? (
                <button
                  type="button"
                  className="flex min-h-11 shrink-0 items-center gap-2 rounded-xl border border-[#C7D2C9] px-3 text-[14px]"
                  aria-label={t("catalog.stock.change", { product: row.product_name })}
                  onClick={() => setCounting(row)}
                >
                  {quantity}
                  <Pencil className="size-3.5 text-mut" aria-hidden="true" />
                </button>
              ) : (
                <span className="shrink-0 text-[14px]">{quantity}</span>
              )}
            </li>
          )
        })}
      </ul>
      <Link
        to="/settings/inventories?tab=stock"
        className="mt-2 inline-flex min-h-11 items-center text-[13px] font-semibold text-pri underline"
      >
        {t("catalog.stock.history")}
      </Link>
      {counting !== null ? (
        <StockCountDrawer farmId={farmId} item={counting} onClose={() => setCounting(null)} />
      ) : null}
    </section>
  )
}
