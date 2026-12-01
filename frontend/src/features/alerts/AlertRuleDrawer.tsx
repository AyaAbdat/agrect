import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { UNIT_HOURS } from "../../lib/units"
import type { BlockListItem } from "../blocks/types"
import { decimalInput, isDecimal, wireDecimal } from "../weather/format"
import {
  ChoiceChip,
  FieldError,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { ruleErrorState } from "./ruleErrors"
import {
  ALL_HORIZONS,
  RULE_CONDITIONS,
  RULE_REPEATS,
  formatRuleUnit,
  normalizeHorizon,
  type AlertRule,
  type AlertRuleBlocksMode,
  type AlertRuleCondition,
  type AlertRuleParameter,
  type AlertRuleRepeat,
  type AlertRuleTemplate,
} from "./ruleTypes"

const FORM_ID = "weather-alert-rule-form"

function horizonLabelKey(horizon: string): string {
  const norm = normalizeHorizon(horizon)
  if (norm === "now") return "weatherAlerts.horizons.now"
  if (norm === "6") return "weatherAlerts.horizons.6"
  if (norm === "12") return "weatherAlerts.horizons.12"
  if (norm === "24") return "weatherAlerts.horizons.24"
  if (norm === "48") return "weatherAlerts.horizons.48"
  if (norm === "72") return "weatherAlerts.horizons.72"
  return "weatherAlerts.horizons.now"
}

export function parameterLabel(
  code: string,
  t: (key: string, opts?: Record<string, string>) => string,
): string {
  return t(`weatherAlerts.parameters.${code}`, { defaultValue: code.replaceAll("_", " ") })
}

function InlineLabel({
  label,
  tag,
}: {
  label: string
  tag?: "required" | "optional"
}) {
  const { t } = useTranslation()
  return (
    <span className="mb-1.5 flex items-center gap-2">
      <span className="text-[13px] font-semibold">{label}</span>
      {tag === "required" ? (
        <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[10px] font-semibold text-amb">
          {t("weather.required")}
        </span>
      ) : null}
      {tag === "optional" ? (
        <span className="rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[10px] font-semibold text-mut">
          {t("weather.optional")}
        </span>
      ) : null}
    </span>
  )
}

export function AlertRuleDrawer({
  open,
  onOpenChange,
  farmId,
  userId,
  blocks,
  currentBlockId,
  parameters,
  rule = null,
  template = null,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string | null
  userId: string | null
  blocks: BlockListItem[]
  currentBlockId: string | null
  parameters: AlertRuleParameter[]
  rule?: AlertRule | null
  template?: AlertRuleTemplate | null
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const isEdit = rule !== null

  const [name, setName] = useState("")
  const [parameter, setParameter] = useState("")
  const [condition, setCondition] = useState<AlertRuleCondition>("above")
  const [threshold, setThreshold] = useState("")
  const [thresholdHigh, setThresholdHigh] = useState("")
  const [lastingH, setLastingH] = useState("")
  const [horizon, setHorizon] = useState<string>("now")
  const [blocksMode, setBlocksMode] = useState<AlertRuleBlocksMode>("all")
  const [blockIds, setBlockIds] = useState<string[]>([])
  const [repeat, setRepeat] = useState<AlertRuleRepeat>("once_per_event")
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  const paramByCode = useMemo(
    () => new Map(parameters.map((item) => [item.code, item])),
    [parameters],
  )
  const selectedParam = parameter !== "" ? paramByCode.get(parameter) : undefined

  const allowedHorizons = useMemo(() => {
    if (selectedParam === undefined || selectedParam.horizons.length === 0) {
      return [...ALL_HORIZONS]
    }
    return selectedParam.horizons.map((h) => normalizeHorizon(h))
  }, [selectedParam])

  useEffect(() => {
    if (!open) return
    setFormError(null)
    setFieldErrors({})
    if (rule !== null) {
      setName(rule.name)
      setParameter(rule.parameter)
      setCondition(rule.condition)
      setThreshold(decimalInput(String(rule.threshold)))
      setThresholdHigh(
        rule.threshold_high === null || rule.threshold_high === undefined
          ? ""
          : decimalInput(String(rule.threshold_high)),
      )
      setLastingH(rule.lasting_h === null ? "" : String(rule.lasting_h))
      setHorizon(normalizeHorizon(rule.horizon))
      setBlocksMode(rule.blocks)
      setBlockIds(rule.block_ids)
      setRepeat(rule.repeat)
    } else if (template !== null) {
      setName("")
      setParameter(template.parameter)
      setCondition(template.condition)
      setThreshold("")
      setThresholdHigh("")
      setLastingH("")
      setHorizon(normalizeHorizon(template.horizon))
      setBlocksMode("all")
      setBlockIds(currentBlockId !== null ? [currentBlockId] : [])
      setRepeat("once_per_event")
    } else {
      setName("")
      setParameter("")
      setCondition("above")
      setThreshold("")
      setThresholdHigh("")
      setLastingH("")
      setHorizon("now")
      setBlocksMode("all")
      setBlockIds(currentBlockId !== null ? [currentBlockId] : [])
      setRepeat("once_per_event")
    }
  }, [open, rule, template, currentBlockId])

  useEffect(() => {
    if (!open) return
    if (allowedHorizons.length > 0 && !allowedHorizons.includes(horizon)) {
      setHorizon(allowedHorizons[0] ?? "now")
    }
  }, [open, allowedHorizons, horizon])

  function toggleBlock(id: string) {
    setBlockIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
    setFieldErrors((prev) => {
      if (prev.block_ids === undefined) return prev
      const next = { ...prev }
      delete next.block_ids
      return next
    })
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (farmId === null || saving) return

    const nextErrors: Record<string, string> = {}
    const trimmedName = name.trim()
    if (trimmedName === "") nextErrors.name = "weatherAlerts.errors.nameRequired"
    if (parameter === "") nextErrors.parameter = "weatherAlerts.errors.parameterRequired"
    if (threshold.trim() === "") {
      nextErrors.threshold = "weatherAlerts.errors.thresholdRequired"
    } else if (!isDecimal(threshold)) {
      nextErrors.threshold = "weatherAlerts.errors.thresholdInvalid"
    }
    if (condition === "between") {
      if (thresholdHigh.trim() === "") {
        nextErrors.threshold_high = "weatherAlerts.errors.thresholdHighRequired"
      } else if (!isDecimal(thresholdHigh)) {
        nextErrors.threshold_high = "weatherAlerts.errors.thresholdInvalid"
      }
    }
    if (lastingH.trim() !== "") {
      const parsedLasting = Number(lastingH.trim())
      if (!/^\d+$/.test(lastingH.trim()) || parsedLasting < 1 || parsedLasting > 72) {
        nextErrors.lasting_h = "weatherAlerts.errors.lastingInvalid"
      }
    }
    if (blocksMode === "chosen" && blockIds.length === 0) {
      nextErrors.block_ids = "weatherAlerts.errors.blocksRequired"
    }
    if (userId === null) {
      nextErrors.notify_user_ids = "weatherAlerts.errors.notifyRequired"
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors)
      setFormError(null)
      return
    }

    setSaving(true)
    setFormError(null)
    setFieldErrors({})

    const payload = {
      name: trimmedName,
      parameter,
      condition,
      threshold: wireDecimal(threshold),
      threshold_high: condition === "between" ? wireDecimal(thresholdHigh) : null,
      lasting_h: lastingH.trim() === "" ? null : Number(lastingH.trim()),
      horizon,
      blocks: blocksMode,
      block_ids: blocksMode === "chosen" ? blockIds : [],
      notify_user_ids: userId !== null ? [userId] : [],
      channels: ["app"],
      repeat,
    }

    try {
      if (isEdit) {
        await apiSend<AlertRule>(
          "PATCH",
          `/v1/farms/${farmId}/alert-rules/${rule.id}`,
          payload,
          { "If-Match": String(rule.version) },
        )
      } else {
        await apiSend<AlertRule>("POST", `/v1/farms/${farmId}/alert-rules`, payload)
      }
      await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
      await queryClient.invalidateQueries({ queryKey: ["alerts", farmId] })
      onOpenChange(false)
    } catch (error: unknown) {
      const state = ruleErrorState(error)
      setFormError(state.form)
      setFieldErrors(state.fields)
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["alert-rules", farmId] })
      }
    } finally {
      setSaving(false)
    }
  }

  const unitText = formatRuleUnit(selectedParam?.unit) || t("common.missing")

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("weatherAlerts.drawerCrumb")}
      title={isEdit ? t("weatherAlerts.drawerEdit") : t("weatherAlerts.drawerNew")}
      footer={
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            className={outlineBtn}
            disabled={saving}
            onClick={() => onOpenChange(false)}
          >
            {t("weatherAlerts.cancel")}
          </button>
          <button
            type="submit"
            form={FORM_ID}
            className={primaryBtn}
            disabled={saving || farmId === null}
          >
            {saving
              ? t("weatherAlerts.saving")
              : isEdit
                ? t("weatherAlerts.saveChanges")
                : t("weatherAlerts.saveAlert")}
          </button>
        </div>
      }
    >
      <form id={FORM_ID} onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4" noValidate>
        {formError !== null ? (
          <div
            role="alert"
            className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
          >
            {t(formError)}
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-3">
          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.nameLabel")} tag="required" />
            <input
              type="text"
              value={name}
              placeholder={t("weatherAlerts.namePlaceholder")}
              onChange={(e) => {
                setName(e.target.value)
                setFieldErrors((prev) => ({ ...prev, name: "" }))
              }}
              aria-invalid={Boolean(fieldErrors.name)}
              className={fieldClass}
            />
            <FieldError message={fieldErrors.name} />
          </label>

          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.parameterLabel")} tag="required" />
            <select
              value={parameter}
              onChange={(e) => {
                setParameter(e.target.value)
                setFieldErrors((prev) => ({ ...prev, parameter: "" }))
              }}
              aria-invalid={Boolean(fieldErrors.parameter)}
              className={fieldClass}
            >
              <option value="">{t("weatherAlerts.choose")}</option>
              {parameters.map((param) => (
                <option key={param.code} value={param.code} disabled={!param.available}>
                  {parameterLabel(param.code, t)}
                  {!param.available ? ` (${t("settings.phase2")})` : ""}
                </option>
              ))}
            </select>
            <FieldError message={fieldErrors.parameter} />
          </label>
        </div>

        <div>
          <InlineLabel label={t("weatherAlerts.conditionLabel")} tag="required" />
          <div className="flex flex-wrap gap-2">
            {RULE_CONDITIONS.map((item) => (
              <ChoiceChip
                key={item}
                selected={condition === item}
                onClick={() => {
                  setCondition(item)
                  if (item !== "between") setThresholdHigh("")
                }}
              >
                {t(`weatherAlerts.conditions.${item}`)}
              </ChoiceChip>
            ))}
          </div>
          <FieldError message={fieldErrors.condition} />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.thresholdLabel")} tag="required" />
            <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] bg-white pe-3 focus-within:ring-2 focus-within:ring-mint">
              <input
                type="text"
                inputMode="decimal"
                dir="ltr"
                lang="en"
                autoComplete="off"
                value={threshold}
                onChange={(e) => {
                  setThreshold(e.target.value)
                  setFieldErrors((prev) => ({ ...prev, threshold: "" }))
                }}
                aria-invalid={Boolean(fieldErrors.threshold)}
                className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
              />
              <span className="shrink-0 text-[12px] text-mut" dir="ltr">
                {unitText}
              </span>
            </span>
            <FieldError message={fieldErrors.threshold} />
          </label>

          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.lastingLabel")} tag="optional" />
            <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] bg-white pe-3 focus-within:ring-2 focus-within:ring-mint">
              <input
                type="text"
                inputMode="numeric"
                dir="ltr"
                lang="en"
                autoComplete="off"
                value={lastingH}
                onChange={(e) => {
                  setLastingH(e.target.value)
                  setFieldErrors((prev) => ({ ...prev, lasting_h: "" }))
                }}
                aria-invalid={Boolean(fieldErrors.lasting_h)}
                className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
              />
              <span className="shrink-0 text-[12px] text-mut" dir="ltr">
                {UNIT_HOURS}
              </span>
            </span>
            <FieldError message={fieldErrors.lasting_h} />
          </label>
        </div>

        {condition === "between" ? (
          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.thresholdHighLabel")} tag="required" />
            <span className="flex h-10 items-center rounded-[10px] border border-[#C7D2C9] bg-white pe-3 focus-within:ring-2 focus-within:ring-mint">
              <input
                type="text"
                inputMode="decimal"
                dir="ltr"
                lang="en"
                autoComplete="off"
                value={thresholdHigh}
                onChange={(e) => {
                  setThresholdHigh(e.target.value)
                  setFieldErrors((prev) => ({ ...prev, threshold_high: "" }))
                }}
                aria-invalid={Boolean(fieldErrors.threshold_high)}
                className="h-full min-w-0 flex-1 bg-transparent px-3 text-[13px] outline-none"
              />
              <span className="shrink-0 text-[12px] text-mut" dir="ltr">
                {unitText}
              </span>
            </span>
            <FieldError message={fieldErrors.threshold_high} />
          </label>
        ) : null}

        <div>
          <InlineLabel label={t("weatherAlerts.whenLabel")} tag="required" />
          <div className="flex flex-wrap gap-2">
            {allowedHorizons.map((item) => (
              <ChoiceChip
                key={item}
                selected={horizon === item}
                onClick={() => setHorizon(item)}
              >
                {t(horizonLabelKey(item))}
              </ChoiceChip>
            ))}
          </div>
          <FieldError message={fieldErrors.horizon} />
        </div>

        <div>
          <InlineLabel label={t("weatherAlerts.blocksLabel")} />
          <div className="flex flex-wrap gap-2">
            <ChoiceChip
              selected={blocksMode === "all"}
              onClick={() => setBlocksMode("all")}
            >
              {t("weatherAlerts.allBlocks")}
            </ChoiceChip>
            <ChoiceChip
              selected={blocksMode === "chosen"}
              onClick={() => {
                setBlocksMode("chosen")
                if (blockIds.length === 0 && currentBlockId !== null) {
                  setBlockIds([currentBlockId])
                }
              }}
            >
              {t("weatherAlerts.chosenBlocks")}
            </ChoiceChip>
          </div>
          {blocksMode === "chosen" ? (
            <div className="mt-2.5 flex flex-wrap gap-2 rounded-xl border border-line bg-[#F9FAFB] p-3">
              {blocks.map((block) => (
                <ChoiceChip
                  key={block.id}
                  selected={blockIds.includes(block.id)}
                  onClick={() => toggleBlock(block.id)}
                >
                  {block.name}
                </ChoiceChip>
              ))}
            </div>
          ) : null}
          <FieldError message={fieldErrors.block_ids} />
        </div>

        <div className="grid grid-cols-[1.2fr_1fr] gap-3">
          <label className="block min-w-0">
            <InlineLabel label={t("weatherAlerts.whoLabel")} tag="required" />
            <select
              value={userId ?? ""}
              onChange={() => {}}
              className={fieldClass}
            >
              <option value={userId ?? ""}>{t("weatherAlerts.whoMe")}</option>
            </select>
            <FieldError message={fieldErrors.notify_user_ids} />
          </label>

          <div>
            <InlineLabel label={t("weatherAlerts.howLabel")} />
            <div className="flex flex-wrap gap-2">
              <ChoiceChip selected onClick={() => {}}>
                {t("weatherAlerts.channelApp")}
              </ChoiceChip>
              <ChoiceChip
                selected={false}
                disabled
                badge={t("settings.phase2")}
              >
                {t("weatherAlerts.channelSms")}
              </ChoiceChip>
            </div>
          </div>
        </div>

        <div>
          <InlineLabel label={t("weatherAlerts.repeatLabel")} />
          <div className="flex flex-wrap gap-2">
            {RULE_REPEATS.map((item) => (
              <ChoiceChip
                key={item}
                selected={repeat === item}
                onClick={() => setRepeat(item)}
              >
                {t(`weatherAlerts.repeat.${item}`)}
              </ChoiceChip>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#BBF7D0] bg-mint px-3.5 py-3 text-[12px] text-pri">
          <p className="font-bold">{t("weatherAlerts.frostNoteTitle")}</p>
          <p className="mt-0.5 leading-snug">{t("weatherAlerts.frostNoteBody")}</p>
        </div>
      </form>
    </Drawer>
  )
}
