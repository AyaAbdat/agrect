import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ChevronRight, Plus } from "lucide-react"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { useParams } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import { UNIT_HOURS } from "../../lib/units"
import { activeLang, type BlockListItem } from "../blocks/types"
import { ConfirmDialog } from "../station/dialog"
import { asNumber } from "../weather/format"
import {
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { AlertRuleDrawer, parameterLabel } from "./AlertRuleDrawer"
import { formatDateTime } from "./format"
import { ruleErrorState } from "./ruleErrors"
import {
  extractFired,
  extractParameters,
  extractRules,
  extractTemplates,
  formatRuleUnit,
  normalizeHorizon,
  type AlertRule,
  type AlertRuleParameter,
  type AlertRuleTemplate,
  type FiredResponse,
  type ParametersResponse,
  type RulesResponse,
  type TemplatesResponse,
} from "./ruleTypes"

type AlertsTab = "active" | "fired" | "templates"

type FarmBrief = {
  id: string
  timezone: string
}

function templateTitleKey(code: string): string {
  return `weatherAlerts.templates.${code}.title`
}

function templateSubKey(code: string): string {
  return `weatherAlerts.templates.${code}.sub`
}

function horizonText(
  horizon: string,
  t: (key: string) => string,
): string {
  const norm = normalizeHorizon(horizon)
  if (norm === "now") return t("weatherAlerts.horizons.now")
  if (norm === "6") return t("weatherAlerts.horizons.6")
  if (norm === "12") return t("weatherAlerts.horizons.12")
  if (norm === "24") return t("weatherAlerts.horizons.24")
  if (norm === "48") return t("weatherAlerts.horizons.48")
  if (norm === "72") return t("weatherAlerts.horizons.72")
  return norm
}

function formatRuleCondition(
  rule: AlertRule,
  param: AlertRuleParameter | undefined,
  lang: string,
  t: (key: string) => string,
): string {
  const condLabel = t(`weatherAlerts.conditions.${rule.condition}`)
  const unit = formatRuleUnit(rule.unit ?? param?.unit)
  const low = formatNumber(asNumber(String(rule.threshold)), 1, lang)
  if (rule.condition === "between" && rule.threshold_high !== null) {
    const high = formatNumber(asNumber(String(rule.threshold_high)), 1, lang)
    return `${condLabel} ${low} – ${high}${unit !== "" ? ` ${unit}` : ""}`
  }
  return `${condLabel} ${low}${unit !== "" ? ` ${unit}` : ""}`
}

export function WeatherAlertsPage() {
  const { t, i18n } = useTranslation()
  const { blockId } = useParams()
  const { user, currentFarmId } = useAuth()
  const queryClient = useQueryClient()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const farmId = currentFarmId

  const [tab, setTab] = useState<AlertsTab>("active")
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editingRule, setEditingRule] = useState<AlertRule | null>(null)
  const [selectedTemplate, setSelectedTemplate] = useState<AlertRuleTemplate | null>(null)
  const [togglingId, setTogglingId] = useState<string | null>(null)
  const [bannerError, setBannerError] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<AlertRule | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmBrief>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== null,
  })
  const paramsQuery = useQuery({
    queryKey: ["alert-rules", farmId, "parameters"],
    queryFn: () => apiGet<ParametersResponse>(`/v1/farms/${farmId}/alert-rules/parameters`),
    enabled: farmId !== null,
  })
  const templatesQuery = useQuery({
    queryKey: ["alert-rules", farmId, "templates"],
    queryFn: () => apiGet<TemplatesResponse>(`/v1/farms/${farmId}/alert-rules/templates`),
    enabled: farmId !== null,
  })
  const rulesQuery = useQuery({
    queryKey: ["alert-rules", farmId, "list"],
    queryFn: () => apiGet<RulesResponse>(`/v1/farms/${farmId}/alert-rules`),
    enabled: farmId !== null,
  })
  const firedQuery = useQuery({
    queryKey: ["alert-rules", farmId, "fired"],
    queryFn: () => apiGet<FiredResponse>(`/v1/farms/${farmId}/alert-rules/fired`),
    enabled: farmId !== null && tab === "fired",
  })

  const parameters = useMemo(() => extractParameters(paramsQuery.data), [paramsQuery.data])
  const templates = useMemo(() => extractTemplates(templatesQuery.data), [templatesQuery.data])
  const rules = useMemo(() => extractRules(rulesQuery.data), [rulesQuery.data])
  const fired = useMemo(() => extractFired(firedQuery.data), [firedQuery.data])
  const blocks = useMemo(() => blocksQuery.data ?? [], [blocksQuery.data])

  const paramByCode = useMemo(
    () => new Map(parameters.map((item) => [item.code, item])),
    [parameters],
  )
  const blockNameById = useMemo(
    () => new Map(blocks.map((item) => [item.id, item.name])),
    [blocks],
  )

  if (farmId === null) return null

  const loading =
    farmQuery.isPending ||
    paramsQuery.isPending ||
    templatesQuery.isPending ||
    rulesQuery.isPending

  if (loading) return <PageSkeleton />

  const hasError =
    farmQuery.isError || paramsQuery.isError || templatesQuery.isError || rulesQuery.isError
  if (hasError) {
    return (
      <LoadError
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
          void farmQuery.refetch()
        }}
      />
    )
  }

  const timeZone = farmQuery.data?.timezone ?? "UTC"

  function openNew() {
    setEditingRule(null)
    setSelectedTemplate(null)
    setDrawerOpen(true)
  }

  function openTemplate(tpl: AlertRuleTemplate) {
    setEditingRule(null)
    setSelectedTemplate(tpl)
    setDrawerOpen(true)
  }

  function openEdit(rule: AlertRule) {
    setSelectedTemplate(null)
    setEditingRule(rule)
    setDrawerOpen(true)
  }

  async function toggleEnabled(rule: AlertRule) {
    if (farmId === null) return
    setTogglingId(rule.id)
    setBannerError(null)
    try {
      await apiSend<AlertRule>(
        "PATCH",
        `/v1/farms/${farmId}/alert-rules/${rule.id}`,
        { enabled: !rule.enabled },
        { "If-Match": String(rule.version) },
      )
      await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
    } catch (error: unknown) {
      const state = ruleErrorState(error)
      setBannerError(state.form ?? "weatherAlerts.errors.save")
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
      }
    } finally {
      setTogglingId(null)
    }
  }

  async function confirmDelete() {
    if (pendingDelete === null || farmId === null) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/alert-rules/${pendingDelete.id}`,
        undefined,
        { "If-Match": String(pendingDelete.version) },
      )
      await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
      setPendingDelete(null)
    } catch (error: unknown) {
      const state = ruleErrorState(error)
      setDeleteError(state.form ?? "weatherAlerts.errors.delete")
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
      }
    } finally {
      setDeleting(false)
    }
  }

  function TemplatesList() {
    return (
      <section className={cardClass}>
        <h2 className="mb-2 text-[15px] font-bold">{t("weatherAlerts.templatesTitle")}</h2>
        <ul className="divide-y divide-line">
          {templates.map((tpl) => {
            const param = paramByCode.get(tpl.parameter)
            const available = (tpl.available ?? true) && (param?.available ?? true)
            const title = t(templateTitleKey(tpl.code), {
              defaultValue: tpl.code.replaceAll("_", " "),
            })
            const sub = t(templateSubKey(tpl.code), {
              defaultValue: parameterLabel(tpl.parameter, t),
            })

            if (!available) {
              return (
                <li
                  key={tpl.code}
                  aria-disabled="true"
                  className="flex items-center justify-between gap-3 py-3 opacity-60"
                >
                  <div className="min-w-0">
                    <p className="text-[13px] font-semibold text-mut">{title}</p>
                    <p className="text-[11px] text-mut">{sub}</p>
                  </div>
                  <span className="shrink-0 rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[10px] font-semibold text-mut">
                    {t("settings.phase2")}
                  </span>
                </li>
              )
            }

            return (
              <li key={tpl.code}>
                <button
                  type="button"
                  onClick={() => openTemplate(tpl)}
                  className="flex w-full items-center justify-between gap-3 py-3 text-start transition-colors hover:bg-[#F9FAFB]"
                >
                  <div className="min-w-0">
                    <p className="text-[13px] font-semibold text-text">{title}</p>
                    <p className="text-[11px] text-mut">{sub}</p>
                  </div>
                  <ChevronRight
                    className="size-4 shrink-0 text-mut rtl:rotate-180"
                    aria-hidden="true"
                  />
                </button>
              </li>
            )
          })}
        </ul>
      </section>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        crumb={t("weather.crumb")}
        title={t("weatherAlerts.title")}
        sub={t("weatherAlerts.sub")}
        actions={
          <button type="button" className={primaryBtn} onClick={openNew}>
            {t("weatherAlerts.newAlert")}
          </button>
        }
      />

      <div className="flex items-center gap-6 border-b border-line" role="tablist">
        {(["active", "fired", "templates"] as AlertsTab[]).map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={tab === item}
            onClick={() => setTab(item)}
            className={`-mb-px border-b-2 pb-2.5 text-[13px] font-semibold transition-colors ${
              tab === item
                ? "border-pri text-text"
                : "border-transparent text-mut hover:text-text"
            }`}
          >
            {t(`weatherAlerts.tabs.${item}`)}
          </button>
        ))}
      </div>

      {bannerError !== null ? (
        <div
          role="alert"
          className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
        >
          {t(bannerError)}
        </div>
      ) : null}

      {tab === "templates" ? (
        <TemplatesList />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)_320px] items-start gap-5">
          {tab === "active" ? (
            <section className={cardClass}>
              {rules.length === 0 ? (
                <div className="flex flex-col items-center justify-center gap-3 px-6 py-24 text-center">
                  <span className="flex size-10 items-center justify-center rounded-xl bg-mint text-pri">
                    <Plus className="size-5" aria-hidden="true" />
                  </span>
                  <p className="text-[16px] font-bold">{t("weatherAlerts.emptyTitle")}</p>
                  <p className="max-w-[360px] text-[13px] text-mut">
                    {t("weatherAlerts.emptyText")}
                  </p>
                  <button type="button" className={primaryBtn} onClick={openNew}>
                    {t("weatherAlerts.newAlert")}
                  </button>
                </div>
              ) : (
                <ul className="divide-y divide-line">
                  {rules.map((rule) => {
                    const param = paramByCode.get(rule.parameter)
                    const scopeLabel =
                      rule.blocks === "all"
                        ? t("weatherAlerts.allBlocks")
                        : rule.block_ids
                            .map((id) => blockNameById.get(id))
                            .filter((name): name is string => name !== undefined)
                            .join(", ") || t("weatherAlerts.chosenBlocks")
                    return (
                      <li
                        key={rule.id}
                        className="flex flex-wrap items-center justify-between gap-3 py-3.5"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <p className="text-[14px] font-semibold text-text">{rule.name}</p>
                            {!rule.enabled ? (
                              <span className="rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[10px] font-semibold text-mut">
                                {t("weatherAlerts.paused")}
                              </span>
                            ) : null}
                          </div>
                          <p className="mt-0.5 text-[12px] text-mut">
                            <span>{parameterLabel(rule.parameter, t)}</span>
                            <span> · </span>
                            <span dir="ltr">
                              {formatRuleCondition(rule, param, lang, t)}
                            </span>
                            {rule.lasting_h !== null && rule.lasting_h > 0 ? (
                              <>
                                <span> · </span>
                                <span dir="ltr">
                                  ≥ {formatNumber(rule.lasting_h, 0, lang)} {UNIT_HOURS}
                                </span>
                              </>
                            ) : null}
                            <span> · </span>
                            <span>{horizonText(rule.horizon, t)}</span>
                            <span> · </span>
                            <span>{scopeLabel}</span>
                          </p>
                        </div>

                        <div className="flex shrink-0 items-center gap-2">
                          <button
                            type="button"
                            role="switch"
                            aria-checked={rule.enabled}
                            aria-label={t("weatherAlerts.toggleEnabled")}
                            disabled={togglingId === rule.id}
                            onClick={() => void toggleEnabled(rule)}
                            className={`relative inline-flex h-6 w-10 shrink-0 items-center rounded-full transition-colors ${
                              rule.enabled ? "bg-pri" : "bg-[#D1D5DB]"
                            }`}
                          >
                            <span
                              className={`inline-block size-4 rounded-full bg-white transition-transform ${
                                rule.enabled
                                  ? "translate-x-5 rtl:-translate-x-5"
                                  : "translate-x-1 rtl:-translate-x-1"
                              }`}
                            />
                          </button>
                          <button
                            type="button"
                            className={outlineBtn}
                            onClick={() => openEdit(rule)}
                          >
                            {t("weatherAlerts.edit")}
                          </button>
                          <button
                            type="button"
                            className={outlineBtn}
                            onClick={() => {
                              setDeleteError(null)
                              setPendingDelete(rule)
                            }}
                          >
                            {t("weatherAlerts.delete")}
                          </button>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>
          ) : (
            <section className={cardClass}>
              {firedQuery.isLoading ? (
                <div className="flex flex-col gap-3">
                  <div className="h-14 animate-pulse rounded-xl bg-[#E5E7EB]" />
                  <div className="h-14 animate-pulse rounded-xl bg-[#E5E7EB]" />
                </div>
              ) : firedQuery.isError ? (
                <LoadError onRetry={() => void firedQuery.refetch()} />
              ) : fired.length === 0 ? (
                <div className="flex flex-col items-center justify-center gap-2 px-6 py-20 text-center">
                  <p className="text-[15px] font-bold">{t("weatherAlerts.firedEmptyTitle")}</p>
                  <p className="max-w-[360px] text-[13px] text-mut">
                    {t("weatherAlerts.firedEmptyText")}
                  </p>
                </div>
              ) : (
                <ul className="divide-y divide-line">
                  {fired.map((item) => {
                    const firedTime = item.fired_at ?? item.last_seen ?? item.first_seen
                    const rawVal = item.value ?? item.params?.value
                    const unit = formatRuleUnit(
                      item.unit ?? (typeof item.params?.unit === "string" ? item.params.unit : ""),
                    )
                    const ruleTitle =
                      item.rule_name ??
                      (typeof item.params?.rule_name === "string" ? item.params.rule_name : null) ??
                      (item.parameter !== null && item.parameter !== undefined
                        ? parameterLabel(item.parameter, t)
                        : t("weatherAlerts.firedItemFallback"))
                    const blockName =
                      item.block_id !== null ? blockNameById.get(item.block_id) : undefined
                    return (
                      <li
                        key={item.id}
                        className="flex flex-wrap items-center justify-between gap-3 py-3"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="text-[13px] font-semibold text-text">{ruleTitle}</p>
                          <p className="text-[12px] text-mut">
                            {firedTime !== undefined ? (
                              <span dir="ltr">{formatDateTime(firedTime, timeZone, lang)}</span>
                            ) : null}
                            {blockName !== undefined ? (
                              <>
                                <span> · </span>
                                <span>{blockName}</span>
                              </>
                            ) : null}
                          </p>
                        </div>
                        {rawVal !== null && rawVal !== undefined ? (
                          <span
                            className="rounded-full bg-mint px-2.5 py-1 text-[12px] font-semibold text-pri"
                            dir="ltr"
                          >
                            {formatNumber(asNumber(String(rawVal)), 1, lang)}
                            {unit !== "" ? ` ${unit}` : ""}
                          </span>
                        ) : null}
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>
          )}

          <TemplatesList />
        </div>
      )}

      <AlertRuleDrawer
        open={drawerOpen}
        onOpenChange={(nextOpen) => {
          setDrawerOpen(nextOpen)
          if (!nextOpen) {
            setEditingRule(null)
            setSelectedTemplate(null)
          }
        }}
        farmId={farmId}
        userId={user?.id ?? null}
        blocks={blocks}
        currentBlockId={blockId ?? null}
        parameters={parameters}
        rule={editingRule}
        template={selectedTemplate}
      />

      {pendingDelete !== null ? (
        <ConfirmDialog
          title={t("weatherAlerts.deleteTitle")}
          text={t("weatherAlerts.deleteText")}
          cancelLabel={t("weatherAlerts.cancel")}
          confirmLabel={t("weatherAlerts.delete")}
          pending={deleting}
          error={deleteError === null ? null : t(deleteError)}
          onCancel={() => {
            setPendingDelete(null)
            setDeleteError(null)
          }}
          onConfirm={() => void confirmDelete()}
        />
      ) : null}
    </div>
  )
}
