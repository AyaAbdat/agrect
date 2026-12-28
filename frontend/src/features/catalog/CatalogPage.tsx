import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useSearchParams } from "react-router"
import { useAuth } from "../../app/auth"
import { IfCanAdd } from "../../components/IfCanAdd"
import { apiGet } from "../../lib/api"
import { ProductDrawer } from "../journal/ProductDrawer"
import type { Product, ProductList } from "../journal/types"
import { LoadError, PageHeader, PageSkeleton } from "../weather/ui"
import { CatalogBrowser } from "./CatalogBrowser"
import { CustomProductDrawer } from "./CustomProductDrawer"
import { MyStock } from "./MyStock"

type View = "catalog" | "stock"

/** The product catalogue and the farm's stock (P7, D-137). */
export function CatalogPage() {
  const { t } = useTranslation()
  const { currentFarmId: farmId } = useAuth()
  const [params, setParams] = useSearchParams()
  const view: View = params.get("view") === "stock" ? "stock" : "catalog"
  const [creating, setCreating] = useState(false)
  const [labelling, setLabelling] = useState<Product | null>(null)
  const query = useQuery({
    queryKey: ["products", farmId],
    queryFn: () => apiGet<ProductList>(`/v1/farms/${farmId}/products`),
    enabled: farmId !== null,
  })
  if (farmId === null) return null

  const setView = (next: View) => setParams(next === "stock" ? { view: next } : {}, { replace: true })
  const addOwn = (
    <IfCanAdd part="pests_spraying" action="add_logs">
      <button
        type="button"
        className="min-h-11 rounded-full border border-line bg-white px-4 text-[13px] font-semibold"
        onClick={() => setCreating(true)}
      >
        {t("catalog.own.title")}
      </button>
    </IfCanAdd>
  )

  return (
    <div className="flex flex-col gap-4">
      <PageHeader crumb={t("nav.farm")} title={t("catalog.title")} sub={t("catalog.sub")} />
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line">
        <div className="flex gap-1">
          {(["catalog", "stock"] as const).map((row) => (
            <button
              key={row}
              type="button"
              aria-pressed={view === row}
              onClick={() => setView(row)}
              className={`-mb-px min-h-11 border-b-2 px-3 text-[13px] font-semibold ${
                view === row ? "border-pri text-pri" : "border-transparent text-mut"
              }`}
            >
              {t(row === "stock" ? "catalog.stock.title" : "catalog.title")}
            </button>
          ))}
        </div>
        <div className="pb-2">{addOwn}</div>
      </div>
      {view === "stock" ? (
        <MyStock farmId={farmId} onBrowse={() => setView("catalog")} />
      ) : query.isLoading ? (
        <PageSkeleton />
      ) : query.data === undefined ? (
        <LoadError onRetry={() => void query.refetch()} pending={query.isFetching} />
      ) : (
        <CatalogBrowser farmId={farmId} products={query.data.products} onAddOwn={addOwn} />
      )}
      {creating ? (
        <CustomProductDrawer
          farmId={farmId}
          onClose={() => setCreating(false)}
          onSaved={(product, label) => {
            setCreating(false)
            if (label) setLabelling(product)
            else setView("stock")
          }}
        />
      ) : null}
      <ProductDrawer
        open={labelling !== null}
        onOpenChange={(open) => {
          if (!open) setLabelling(null)
        }}
        farmId={farmId}
        product={labelling}
        onSaved={() => setLabelling(null)}
      />
    </div>
  )
}
