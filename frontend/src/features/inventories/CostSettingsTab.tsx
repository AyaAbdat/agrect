import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { Switch } from "../../components/Modal"
import { canAdd, canSee, seesMoney, type Money } from "../../lib/access"
import { apiGet, apiSend } from "../../lib/api"
import { activeLang } from "../blocks/types"
import { FixedCostTag } from "../costs/panels"
import type { ProductList } from "../journal/types"
import { FormError, Tag, cardClass, outlineButton } from "../pivots/ui"
import type { FarmClock } from "../soilwater/types"
import type { WorkerList } from "../team/types"
import { farmToday, formatMediumDate } from "../weather/format"
import { LoadError, PageSkeleton } from "../weather/ui"
import { PriceDrawer } from "./PriceDrawer"
import { RateDrawer, type RateTarget } from "./RateDrawer"
import { ReasonDialog } from "./ReasonDialog"
import { costSettingsKey, type CostSettings, type MachineRate, type WorkerRate } from "./costSettings"
import { inventoryErrorState } from "./errors"
import { shownMoney } from "./money"
import type { Price, PriceList } from "./types"

/** One dated amount, whatever it prices. */
type Entry = {
  kind: "price" | "rate"
  id: string
  group: string
  name: string
  unit: string
  valid_from: string
  amount: string | null
  owner: object
  onEdit: () => void
  deletePath: string
  version: number
}

const smallAction = "inline-flex min-h-11 items-center px-2 text-[13px] font-semibold"

/** Amounts with start dates, one group per thing priced; the one in force today is marked. */
function DatedAmounts({
  entries,
  today,
  editable,
  onDelete,
}: {
  entries: Entry[]
  today: string
  editable: boolean
  onDelete: (entry: Entry) => void
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  if (entries.length === 0) {
    return <p className="py-6 text-center text-[13px] text-mut">{t("costSettings.empty")}</p>
  }
  const groups = new Map<string, Entry[]>()
  for (const entry of entries) groups.set(entry.group, [...(groups.get(entry.group) ?? []), entry])
  const sorted = [...groups.values()].sort((a, b) => a[0].name.localeCompare(b[0].name, lang))
  return (
    <ul className="mt-3 flex flex-col gap-2">
      {sorted.map((group) => {
        const rows = [...group].sort((a, b) => (a.valid_from < b.valid_from ? 1 : -1))
        const inForce = rows.find((row) => row.valid_from <= today)
        return (
          <li key={rows[0].group} className="rounded-xl border border-line p-3">
            <p className="text-[14px] font-semibold break-words">{rows[0].name}</p>
            <ul className="mt-1 flex flex-col">
              {rows.map((row) => (
                <li key={row.id} className="flex flex-wrap items-center justify-between gap-x-3">
                  <span className={`text-[13px] ${row === inForce ? "" : "text-mut"}`}>
                    <span dir="ltr" className="font-semibold">
                      {shownMoney(row.owner, row.amount, lang, t, 2)} {row.unit}
                    </span>{" "}
                    · {t("inventories.prices.from")} {formatMediumDate(row.valid_from, lang)}
                    {row === inForce ? (
                      <span className="ms-2 rounded-full bg-mint px-2 py-0.5 text-[12px] font-semibold text-pri">
                        {t("costSettings.today")}
                      </span>
                    ) : null}
                  </span>
                  {editable ? (
                    <span className="flex items-center">
                      <button type="button" className={`${smallAction} text-pri`} onClick={row.onEdit}>
                        {t("journal.edit")}
                      </button>
                      <button type="button" className={`${smallAction} text-red`} onClick={() => onDelete(row)}>
                        {t("journal.delete")}
                      </button>
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </li>
        )
      })}
    </ul>
  )
}

function Section({
  title,
  hint,
  onAdd,
  children,
}: {
  title: string
  hint?: string
  onAdd?: () => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <section className={cardClass}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[15px] font-bold">
          {title}
          <Tag kind="entered" />
        </h2>
        {onAdd !== undefined ? (
          <button type="button" className={outlineButton} onClick={onAdd}>
            {t("inventories.prices.add")}
          </button>
        ) : null}
      </div>
      {hint !== undefined ? <p className="mt-1 text-[12px] text-mut">{hint}</p> : null}
      {children}
    </section>
  )
}

/** Settings > Inventories > Cost settings (D-129). */
export function CostSettingsTab() {
  const { t } = useTranslation()
  const { currentFarmId: farmId, access } = useAuth()
  const queryClient = useQueryClient()
  const [priceDrawer, setPriceDrawer] = useState<{ resource: "product" | "fuel_l"; price: Price | null } | null>(null)
  const [rateDrawer, setRateDrawer] = useState<RateTarget | null>(null)
  const [deleting, setDeleting] = useState<Entry | null>(null)
  const [pending, setPending] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [switchError, setSwitchError] = useState<string | null>(null)

  const seesSettings = canSee(access, "farm_settings")
  const seesProducts = canSee(access, "pests_spraying")
  const seesTeam = canSee(access, "team_tasks")
  const get = <T,>(key: string, enabled: boolean) => ({
    queryKey: [key, farmId],
    queryFn: () => apiGet<T>(`/v1/farms/${farmId}/${key}`),
    enabled: farmId !== null && enabled,
  })
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const settingsQuery = useQuery({ ...get<CostSettings>("cost-settings", true), queryKey: costSettingsKey(farmId) })
  const pricesQuery = useQuery(get<PriceList>("prices", true))
  const productsQuery = useQuery(get<ProductList>("products", seesProducts))
  const machineRatesQuery = useQuery(get<{ rates: MachineRate[] }>("machine-rates", seesSettings))
  const workerRatesQuery = useQuery(get<{ rates: WorkerRate[] }>("worker-rates", seesSettings))
  const workersQuery = useQuery(get<WorkerList>("workers", seesTeam))
  const machinesQuery = useQuery(get<{ machines: { id: string; name: string }[] }>("task-machines", seesTeam))

  const needed = [
    farmQuery,
    settingsQuery,
    pricesQuery,
    ...(seesProducts ? [productsQuery] : []),
    ...(seesSettings ? [machineRatesQuery, workerRatesQuery] : []),
  ]
  if (farmId === null) return null
  if (needed.some((query) => query.isError)) {
    return <LoadError onRetry={() => needed.forEach((query) => void query.refetch())} />
  }
  if (
    needed.some((query) => query.isPending) ||
    settingsQuery.data === undefined ||
    pricesQuery.data === undefined ||
    farmQuery.data === undefined
  ) {
    return <PageSkeleton />
  }

  const settings = settingsQuery.data
  const today = farmToday(farmQuery.data.timezone)
  const products = productsQuery.data?.products ?? []
  const people = (workersQuery.data?.workers ?? []).filter((row) => row.active && row.status !== "removed")
  const machines = machinesQuery.data?.machines ?? []
  const dzd = t("common.dzd")
  const mayEdit = (money: Money) => canAdd(access, "farm_settings") && seesMoney(access, money)

  const priceEntries = (resource: "product" | "fuel_l"): Entry[] =>
    pricesQuery.data.prices
      .filter((row) => row.resource === resource)
      .map((row) => ({
        kind: "price",
        id: row.id,
        group: row.product_id ?? resource,
        name:
          resource === "product"
            ? (products.find((item) => item.id === row.product_id)?.name ?? t("common.missing"))
            : t("costSettings.dieselPrice"),
        unit: `${dzd}/${t(`journal.units.${row.unit}`, { defaultValue: row.unit })}`,
        valid_from: row.valid_from,
        amount: row.dzd_per_unit,
        owner: row,
        onEdit: () => setPriceDrawer({ resource, price: row }),
        deletePath: `/v1/prices/${row.id}`,
        version: row.version,
      }))
  const wageEntries: Entry[] = (workerRatesQuery.data?.rates ?? []).map((row) => ({
    kind: "rate",
    id: row.id,
    group: row.worker_id ?? `role:${row.role}`,
    name: row.role !== null ? t("costSettings.everyJob", { job: t(`team.roles.${row.role}`) }) : (row.worker_name ?? ""),
    unit: `${dzd}/h`,
    valid_from: row.valid_from,
    amount: row.dzd_per_h,
    owner: row,
    onEdit: () => setRateDrawer({ kind: "wage", rate: row }),
    deletePath: `/v1/worker-rates/${row.id}`,
    version: row.version,
  }))
  const machineEntries: Entry[] = (machineRatesQuery.data?.rates ?? []).map((row) => ({
    kind: "rate",
    id: row.id,
    group: row.machine_id,
    name: row.machine_name,
    unit: `${dzd}/h`,
    valid_from: row.valid_from,
    amount: row.dzd_per_h,
    owner: row,
    onEdit: () => setRateDrawer({ kind: "machine", rate: row }),
    deletePath: `/v1/machine-rates/${row.id}`,
    version: row.version,
  }))

  /** Prices, rates and switches change every total shown in the app. */
  function refresh() {
    void queryClient.invalidateQueries()
  }

  async function saveSwitch(change: Partial<Pick<CostSettings, "count_labour" | "count_equipment">>) {
    setPending(true)
    setSwitchError(null)
    try {
      const saved = await apiSend<CostSettings>(
        "PUT",
        `/v1/farms/${farmId}/cost-settings`,
        { count_labour: settings.count_labour, count_equipment: settings.count_equipment, ...change },
        { "If-Match": String(settings.version) },
      )
      queryClient.setQueryData(costSettingsKey(farmId), saved)
    } catch (error) {
      setSwitchError(inventoryErrorState(error).form ?? "inventories.errors.save")
    }
    setPending(false)
    refresh()
  }

  async function confirmDelete(reason: string) {
    if (deleting === null) return
    setPending(true)
    setDeleteError(null)
    try {
      await apiSend("DELETE", `${deleting.deletePath}?reason=${encodeURIComponent(reason)}`, undefined, {
        "If-Match": String(deleting.version),
      })
      setDeleting(null)
      refresh()
    } catch (error) {
      setDeleteError(inventoryErrorState(error).form ?? "inventories.errors.save")
    }
    setPending(false)
  }

  const canSwitch = canAdd(access, "farm_settings") && !pending
  const switches = [
    { key: "count_labour", on: settings.count_labour, label: "countLabour", fixed: t("costs.labourFixed") },
    { key: "count_equipment", on: settings.count_equipment, label: "countEquipment", fixed: t("costs.equipmentFixed") },
  ] as const
  const locked = <p className="py-4 text-[13px] text-mut">{t("costSettings.noAccess")}</p>
  const amounts = (entries: Entry[], money: Money) => (
    <DatedAmounts
      entries={entries}
      today={today}
      editable={mayEdit(money)}
      onDelete={(entry) => {
        setDeleteError(null)
        setDeleting(entry)
      }}
    />
  )

  return (
    <div className="flex flex-col gap-3">
      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("costSettings.countTitle")}</h2>
        <p className="mt-1 text-[12px] text-mut">{t("costSettings.countHint")}</p>
        <ul className="mt-3 flex flex-col gap-3">
          {switches.map((item) => (
            <li key={item.key} className="flex items-center justify-between gap-4 rounded-xl border border-line p-3">
              <div className="min-w-0">
                <p className="text-[14px] font-semibold">{t(`costSettings.${item.label}`)}</p>
                <p className="mt-0.5 text-[12px] text-mut">{t(`costSettings.${item.label}Hint`)}</p>
                {!item.on ? (
                  <p className="mt-2">
                    <FixedCostTag label={item.fixed} />
                  </p>
                ) : null}
              </div>
              <Switch
                checked={item.on}
                disabled={!canSwitch}
                label={t(`costSettings.${item.label}`)}
                onChange={(next) => void saveSwitch({ [item.key]: next })}
              />
            </li>
          ))}
        </ul>
        <FormError message={switchError} />
      </section>

      <Section
        title={t("costSettings.products")}
        onAdd={
          mayEdit("inputs") && products.length > 0
            ? () => setPriceDrawer({ resource: "product", price: null })
            : undefined
        }
      >
        {seesProducts ? amounts(priceEntries("product"), "inputs") : locked}
      </Section>

      <Section
        title={t("costSettings.diesel")}
        onAdd={mayEdit("fuel_genset") ? () => setPriceDrawer({ resource: "fuel_l", price: null }) : undefined}
      >
        {amounts(priceEntries("fuel_l"), "fuel_genset")}
      </Section>

      {settings.count_labour ? (
        <Section
          title={t("costSettings.wages")}
          hint={t("costSettings.wagesHint")}
          onAdd={mayEdit("wages") ? () => setRateDrawer({ kind: "wage", rate: null }) : undefined}
        >
          {seesSettings ? amounts(wageEntries, "wages") : locked}
        </Section>
      ) : null}

      {settings.count_equipment ? (
        <Section
          title={t("costSettings.running")}
          hint={t("costSettings.runningHint")}
          onAdd={
            mayEdit("fuel_genset") && machines.length > 0
              ? () => setRateDrawer({ kind: "machine", rate: null })
              : undefined
          }
        >
          {seesSettings ? amounts(machineEntries, "fuel_genset") : locked}
          {seesSettings && machinesQuery.data !== undefined && machines.length === 0 ? (
            <p className="text-center text-[12px] text-mut">{t("costSettings.noMachines")}</p>
          ) : null}
        </Section>
      ) : null}

      {priceDrawer !== null ? (
        <PriceDrawer
          open
          onOpenChange={(open) => {
            if (!open) setPriceDrawer(null)
          }}
          farmId={farmId}
          resource={priceDrawer.resource}
          products={products}
          price={priceDrawer.price}
          onSaved={refresh}
        />
      ) : null}
      {rateDrawer !== null ? (
        <RateDrawer
          farmId={farmId}
          target={rateDrawer}
          people={people}
          machines={machines}
          today={today}
          onClose={() => setRateDrawer(null)}
          onSaved={refresh}
        />
      ) : null}
      {deleting !== null ? (
        <ReasonDialog
          title={t("inventories.prices.deleteTitle")}
          text={t(deleting.kind === "rate" ? "costSettings.rateDeleteText" : "inventories.prices.deleteText")}
          label={t("inventories.prices.reason")}
          cancelLabel={t("journal.cancel")}
          confirmLabel={t("journal.delete")}
          pending={pending}
          error={deleteError === null ? null : t(deleteError)}
          onCancel={() => setDeleting(null)}
          onConfirm={(reason) => void confirmDelete(reason)}
        />
      ) : null}
    </div>
  )
}
