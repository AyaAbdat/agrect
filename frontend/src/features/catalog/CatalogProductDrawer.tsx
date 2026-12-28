import { useQuery } from "@tanstack/react-query"
import { useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { IfCanAdd } from "../../components/IfCanAdd"
import { apiGet } from "../../lib/api"
import { activeLang } from "../blocks/types"
import { amount } from "../inventories/money"
import type { Product } from "../journal/types"
import { LoadError, PageSkeleton } from "../weather/ui"
import { AddToStockForm } from "./AddToStockForm"
import { CheckLabelTag, ProductPhoto } from "./catalogUi"
import {
  shownBrand,
  type CatalogDose,
  type CatalogProduct,
  type CatalogProductDetail,
  type FromCatalogResult,
} from "./types"

const FORM_ID = "catalog-add-stock"
const wideBtn = "min-h-12 w-full rounded-full bg-pri px-4 text-[14px] font-semibold text-white disabled:opacity-60"

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-3">
      <h2 className="text-[14px] font-bold">{title}</h2>
      <div className="mt-2">{children}</div>
    </section>
  )
}

function doseText(dose: CatalogDose, lang: string): string {
  if (dose.value_min === null && dose.value_max === null) return dose.value_raw ?? "—"
  const [low, high] = [dose.value_min ?? dose.value_max, dose.value_max ?? dose.value_min]
  const range = low === high ? amount(low, lang) : `${amount(low, lang)}–${amount(high, lang)}`
  return `${range} ${dose.unit ?? ""}`.trim()
}

/** Country names we translate; any other is shown as its source writes it. */
function useCountry() {
  const { t } = useTranslation()
  return (country: string) => t(`catalog.countries.${country}`, { defaultValue: country })
}

function Details({ product, lang }: { product: CatalogProductDetail; lang: string }) {
  const { t } = useTranslation()
  const country = useCountry()
  const doubtful = (field: string) => product.low_confidence_fields.includes(field)
  const foreign = product.country_source !== null && product.country_source !== "algeria"
  const facts = [
    { key: "formulation", label: t("catalog.formulation"), value: product.formulation },
    { key: "category", label: t("catalog.sourceCategory"), value: [product.category, product.subcategory].filter(Boolean).join(" · ") || null },
  ]
  return (
    <div className="flex flex-col gap-4">
      <dl className="flex flex-col gap-2 text-[13px]">
        {facts.map((fact) =>
          fact.value === null ? null : (
            <div key={fact.key}>
              <dt className="text-[12px] text-mut">{fact.label}</dt>
              <dd dir="auto">
                {fact.value} {doubtful(fact.key) ? <CheckLabelTag /> : null}
              </dd>
            </div>
          ),
        )}
      </dl>
      <Section title={t("catalog.composition")}>
        {product.composition.length === 0 ? (
          <p className="text-[13px] text-mut">{t("catalog.notEnoughData")}</p>
        ) : (
          <ul className="flex flex-col gap-1.5 text-[13px]">
            {product.composition.map((line, index) => (
              <li key={index} className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span dir="auto">
                  {line.element}
                  {line.form !== null && line.form !== line.element ? (
                    <span className="text-mut"> ({line.form})</span>
                  ) : null}
                </span>
                <span className="flex items-center gap-2 font-semibold">
                  {line.value === null ? (
                    <span className="font-normal text-mut">{t("catalog.notStated")}</span>
                  ) : (
                    <span dir="ltr">
                      {amount(line.value, lang)} {line.unit ?? ""}
                    </span>
                  )}
                  {line.low_confidence ? <CheckLabelTag /> : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title={t("catalog.doses")}>
        {product.doses_status === "not_enough_data" ? (
          <p className="text-[13px] text-mut">{t("catalog.dosesMissing")}</p>
        ) : (
          <>
            <ul className="flex flex-col gap-3 text-[13px]">
              {product.doses.map((dose, index) => (
                <li key={index}>
                  <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span dir="auto" className="font-semibold">
                      {dose.crop ?? t("catalog.cropNotStated")}
                    </span>
                    <span dir="ltr" className="font-bold">
                      {doseText(dose, lang)}
                    </span>
                  </p>
                  {[dose.target, dose.method === null ? null : t(`catalog.methods.${dose.method}`, { defaultValue: dose.method }), dose.stage, dose.notes].map((text, part) =>
                    text === null ? null : (
                      <p key={part} dir="auto" className="text-[12px] text-mut">
                        {text}
                      </p>
                    ),
                  )}
                  {dose.low_confidence ? <CheckLabelTag /> : null}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[12px] text-mut">{t("catalog.dosesNote")}</p>
          </>
        )}
      </Section>
      {product.target_crops.length > 0 ? (
        <Section title={t("catalog.crops")}>
          {foreign && product.country_source !== null ? (
            <p className="mb-1 text-[12px] text-mut">
              {t("catalog.foreignLabel", { country: country(product.country_source) })}
            </p>
          ) : null}
          <p dir="auto" className="text-[13px]">
            {product.target_crops.join(", ")}
          </p>
        </Section>
      ) : null}
      {product.technology_claims.length > 0 ? (
        <Section title={t("catalog.claims")}>
          <p className="mb-1 text-[12px] text-mut">{t("catalog.claimsNote")}</p>
          <ul className="flex flex-col gap-1.5 text-[13px]">
            {product.technology_claims.map((claim, index) => (
              <li key={index} dir="auto">
                {lang === "en" ? (claim.text_en ?? claim.text) : claim.text}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      <Section title={t("catalog.sources")}>
        <ul className="flex flex-col gap-2 text-[13px]">
          {product.source_rows.map((row) => (
            <li key={row.source}>
              <p>
                {t(`catalog.sourceNames.${row.source}`)}
                {row.country_source === null ? null : (
                  <span className="text-mut"> · {country(row.country_source)}</span>
                )}
              </p>
              {row.source_url === null ? null : (
                <a
                  href={row.source_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  dir="ltr"
                  className="inline-flex min-h-11 max-w-full items-center break-all text-[12px] text-pri underline"
                >
                  {new URL(row.source_url).hostname}
                </a>
              )}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  )
}

/** One catalogue product: what its sources say, and "Add to my stock". */
export function CatalogProductDrawer({
  farmId,
  product,
  products,
  onClose,
}: {
  farmId: string
  product: CatalogProduct
  /** The farm's own list, to find the product already added from this row. */
  products: Product[]
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const [adding, setAdding] = useState(false)
  const [saving, setSaving] = useState(false)
  const [added, setAdded] = useState<FromCatalogResult | null>(null)
  const query = useQuery({
    queryKey: ["catalog-product", product.id],
    queryFn: () => apiGet<CatalogProductDetail>(`/v1/catalog/products/${product.id}`),
  })
  const linked = products.find((row) => row.catalog_product_id === product.id) ?? null

  const footer =
    query.data === undefined ? undefined : adding ? (
      <div className="flex flex-col gap-2">
        <button type="submit" form={FORM_ID} className={wideBtn} disabled={saving}>
          {t("catalog.add.save")}
        </button>
        <button type="button" className="min-h-11 text-[13px] font-semibold text-pri" onClick={() => setAdding(false)}>
          {t("catalog.add.back")}
        </button>
      </div>
    ) : (
      <IfCanAdd part="pests_spraying" action="add_logs">
        <button
          type="button"
          className={wideBtn}
          onClick={() => {
            setAdded(null)
            setAdding(true)
          }}
        >
          {t("catalog.add.title")}
        </button>
      </IfCanAdd>
    )

  return (
    <Drawer
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      crumb={adding ? t("catalog.add.title") : t(`catalog.types.${product.product_type}`)}
      title={`\u2068${product.name}\u2069`}
      sub={shownBrand(product) ?? undefined}
      footer={footer}
    >
      {query.isError ? (
        <LoadError onRetry={() => void query.refetch()} pending={query.isFetching} />
      ) : query.data === undefined ? (
        <PageSkeleton />
      ) : adding ? (
        <AddToStockForm
          formId={FORM_ID}
          farmId={farmId}
          product={query.data}
          linked={linked}
          onSaving={setSaving}
          onSaved={(result) => {
            setAdded(result)
            setAdding(false)
          }}
        />
      ) : (
        <div className="flex flex-col gap-4">
          {added !== null ? (
            <p role="status" className="rounded-xl bg-mint px-4 py-3 text-[13px] font-semibold text-pri">
              {t("catalog.add.done", {
                amount: `${amount(added.qty, lang)} ${t(`journal.units.${added.unit}`)}`,
              })}
            </p>
          ) : linked !== null ? (
            <p className="text-[13px] font-semibold text-pri">{t("catalog.inMyStock")}</p>
          ) : null}
          {product.has_image ? <ProductPhoto id={product.id} hasImage size="sheet" /> : null}
          <Details product={query.data} lang={lang} />
        </div>
      )}
    </Drawer>
  )
}
