import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query"
import { Search } from "lucide-react"
import { useEffect, useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { apiGet } from "../../lib/api"
import { ProductDrawer } from "../journal/ProductDrawer"
import type { Product } from "../journal/types"
import { LoadError, cardClass, fieldClass } from "../weather/ui"
import { CatalogProductDrawer } from "./CatalogProductDrawer"
import { FilterChip, ProductPhoto } from "./catalogUi"
import {
  CATALOG_TYPES,
  shownBrand,
  type CatalogFilter,
  type CatalogProduct,
  type CatalogProductList,
  type CatalogType,
} from "./types"

const PAGE = 30
const FILTERS: CatalogFilter[] = ["preferred", "timac", "mixed"]
type Shown = CatalogFilter | "all" | "mine"

function Card({
  photo,
  name,
  brand,
  type,
  note,
  onClick,
}: {
  photo: ReactNode
  name: string
  brand: string | null
  type: string
  note: string | null
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center gap-3 rounded-2xl border border-line bg-white p-3 text-start"
    >
      {photo}
      <span className="min-w-0">
        <span dir="auto" className="block text-[14px] font-bold leading-snug">
          {name}
        </span>
        {brand !== null ? (
          <span dir="auto" className="block text-[12px] text-mut">
            {brand}
          </span>
        ) : null}
        <span className="mt-1 flex flex-wrap items-center gap-x-2 text-[12px]">
          <span>{type}</span>
          {note !== null ? <span className="font-semibold text-pri">{note}</span> : null}
        </span>
      </span>
    </button>
  )
}

/** Search and filters over the catalogue; "My products" lists the farm's own ones. */
export function CatalogBrowser({
  farmId,
  products,
  onAddOwn,
}: {
  farmId: string
  products: Product[]
  onAddOwn: ReactNode
}) {
  const { t } = useTranslation()
  const [typed, setTyped] = useState("")
  const [q, setQ] = useState("")
  const [shown, setShown] = useState<Shown>("all")
  const [type, setType] = useState<CatalogType | "">("")
  const [open, setOpen] = useState<CatalogProduct | null>(null)
  const [editing, setEditing] = useState<Product | null>(null)

  useEffect(() => {
    const timer = setTimeout(() => setQ(typed.trim()), 300)
    return () => clearTimeout(timer)
  }, [typed])

  const query = useInfiniteQuery({
    queryKey: ["catalog-products", q, shown, type],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: String(PAGE), offset: String(pageParam) })
      if (q !== "") params.set("q", q)
      if (shown !== "all") params.set("filter", shown)
      if (type !== "") params.set("type", type)
      return apiGet<CatalogProductList>(`/v1/catalog/products?${params.toString()}`)
    },
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.products.length, 0)
      return loaded < last.total && last.products.length > 0 ? loaded : undefined
    },
    enabled: shown !== "mine",
    placeholderData: keepPreviousData,
  })

  const words = typed.trim().toLowerCase()
  const mine = products.filter((row) => row.custom && row.name.toLowerCase().includes(words))
  const added = new Set(products.map((row) => row.catalog_product_id))
  const found = query.data?.pages.flatMap((page) => page.products) ?? []
  const total = query.data?.pages.at(-1)?.total ?? 0
  const grid = "grid gap-3 sm:grid-cols-2 xl:grid-cols-3"
  const none = (
    <section className={`${cardClass} py-12 text-center`}>
      <p className="text-[14px] font-bold">{t("catalog.noneTitle")}</p>
      <p className="mx-auto mt-1 max-w-[420px] text-[13px] text-mut">{t("catalog.noneText")}</p>
      <div className="mt-3 flex justify-center">{onAddOwn}</div>
    </section>
  )

  return (
    <div className="flex flex-col gap-3">
      <label className="relative block">
        <span className="sr-only">{t("catalog.search")}</span>
        <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-mut" aria-hidden="true" />
        <input
          type="search"
          className={`${fieldClass} min-h-11 text-[16px] sm:text-[13px] ps-9`}
          placeholder={t("catalog.search")}
          value={typed}
          onChange={(change) => setTyped(change.target.value)}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <FilterChip selected={shown === "all"} onClick={() => setShown("all")}>
          {t("catalog.filters.all")}
        </FilterChip>
        {FILTERS.map((row) => (
          <FilterChip key={row} selected={shown === row} onClick={() => setShown(row)}>
            {t(`catalog.filters.${row}`)}
          </FilterChip>
        ))}
        <FilterChip selected={shown === "mine"} onClick={() => setShown("mine")}>
          {t("catalog.filters.mine")}
        </FilterChip>
        {shown !== "mine" ? (
          <select
            className={`${fieldClass} min-h-11 text-[16px] sm:text-[13px] w-auto! max-w-full`}
            aria-label={t("catalog.type")}
            value={type}
            onChange={(change) => setType(change.target.value as CatalogType | "")}
          >
            <option value="">{t("catalog.allTypes")}</option>
            {CATALOG_TYPES.map((row) => (
              <option key={row} value={row}>
                {t(`catalog.types.${row}`)}
              </option>
            ))}
          </select>
        ) : null}
      </div>
      {shown === "mine" ? (
        mine.length === 0 ? (
          words === "" ? (
            <section className={`${cardClass} py-12 text-center`}>
              <p className="text-[14px] font-bold">{t("catalog.own.emptyTitle")}</p>
              <p className="mx-auto mt-1 max-w-[420px] text-[13px] text-mut">{t("catalog.own.sub")}</p>
              <div className="mt-3 flex justify-center">{onAddOwn}</div>
            </section>
          ) : (
            none
          )
        ) : (
          <div className={grid}>
            {mine.map((row) => (
              <Card
                key={row.id}
                photo={<ProductPhoto id={row.id} hasImage={false} size="card" />}
                name={row.name}
                brand={row.active_ingredient}
                type={t(`journal.productKinds.${row.kind}`)}
                note={null}
                onClick={() => setEditing(row)}
              />
            ))}
          </div>
        )
      ) : query.isError ? (
        <LoadError onRetry={() => void query.refetch()} pending={query.isFetching} />
      ) : query.data === undefined ? (
        <div className={grid} aria-busy="true">
          {[0, 1, 2, 3, 4, 5].map((row) => (
            <div key={row} className="h-20 animate-pulse rounded-2xl bg-[#E5E7EB]" />
          ))}
        </div>
      ) : found.length === 0 ? (
        none
      ) : (
        <>
          <p className="text-[12px] text-mut" role="status">
            {t("catalog.count", { count: total })}
          </p>
          <div className={grid}>
            {found.map((row) => (
              <Card
                key={row.id}
                photo={<ProductPhoto id={row.id} hasImage={row.has_image} size="card" />}
                name={row.name}
                brand={shownBrand(row)}
                type={t(`catalog.types.${row.product_type}`)}
                note={added.has(row.id) ? t("catalog.inMyStock") : null}
                onClick={() => setOpen(row)}
              />
            ))}
          </div>
          {query.hasNextPage ? (
            <button
              type="button"
              className="min-h-11 self-center rounded-full border border-line bg-white px-5 text-[13px] font-semibold"
              disabled={query.isFetchingNextPage}
              onClick={() => void query.fetchNextPage()}
            >
              {t("catalog.showMore")}
            </button>
          ) : null}
        </>
      )}
      {open !== null ? (
        <CatalogProductDrawer farmId={farmId} product={open} products={products} onClose={() => setOpen(null)} />
      ) : null}
      <ProductDrawer
        open={editing !== null}
        onOpenChange={(next) => {
          if (!next) setEditing(null)
        }}
        farmId={farmId}
        product={editing}
        onSaved={() => setEditing(null)}
      />
    </div>
  )
}
