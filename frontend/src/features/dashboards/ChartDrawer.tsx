import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { activeLang, type BlockListItem } from "../blocks/types"
import { shiftIsoDate } from "../weather/format"
import {
  ChoiceChip,
  FieldError,
  FieldLabel,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { dashboardErrorState } from "./errors"
import { groupLabel, groupMetrics, metricLabel, unitLabel } from "./helpers"
import type {
  ChartSeriesSpec,
  DashboardChart,
  DashboardChartPayload,
  MetricOption,
  RangePreset,
} from "./types"
import { DateInput } from "../../components/DateInput"

const FORM_ID = "dashboard-chart-form"
const NONE_VALUE = "__none__"

const RANGE_PRESETS: RangePreset[] = ["last_7d", "last_30d", "season", "custom"]

function MetricSelect({
  value,
  onChange,
  metrics,
  optional,
  placeholder,
  invalid,
}: {
  value: string
  onChange: (code: string) => void
  metrics: MetricOption[]
  optional?: boolean
  placeholder: string
  invalid: boolean
}) {
  const { t } = useTranslation()
  const grouped = useMemo(() => groupMetrics(metrics), [metrics])

  const items = useMemo(() => {
    const map: Record<string, string> = {}
    if (optional) {
      map[NONE_VALUE] = t("dashboards.none")
    }
    for (const metric of metrics) {
      const name = metricLabel(metric.code, t)
      const unit = unitLabel(metric.unit, t)
      map[metric.code] = unit === "" ? name : `${name} (${unit})`
    }
    return map
  }, [metrics, optional, t])

  const selectValue = value === "" ? (optional ? NONE_VALUE : null) : value

  return (
    <Select
      value={selectValue}
      items={items}
      onValueChange={(next) => {
        if (next === null || next === NONE_VALUE) {
          onChange("")
        } else {
          onChange(next)
        }
      }}
    >
      <SelectTrigger
        aria-invalid={invalid}
        className="h-10 w-full rounded-[10px] border-[#C7D2C9] bg-white px-3 text-[13px]"
      >
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent className="z-[60] max-h-72">
        {optional ? (
          <SelectItem value={NONE_VALUE}>{t("dashboards.none")}</SelectItem>
        ) : null}
        {grouped.map((section) => (
          <SelectGroup key={section.group}>
            <SelectLabel>{groupLabel(section.group, t)}</SelectLabel>
            {section.items.map((metric) => {
              const name = metricLabel(metric.code, t)
              const unit = unitLabel(metric.unit, t)
              return (
                <SelectItem
                  key={metric.code}
                  value={metric.code}
                  disabled={!metric.available}
                >
                  <span className="flex flex-1 items-center justify-between gap-2">
                    <span>
                      {name}
                      {unit !== "" ? (
                        <span className="ms-1 text-mut">({unit})</span>
                      ) : null}
                    </span>
                    {!metric.available ? (
                      <span className="shrink-0 rounded-full bg-[#E5E7EB] px-1.5 py-0.5 text-[12px] font-semibold text-mut">
                        {t("dashboards.phase2")}
                      </span>
                    ) : null}
                  </span>
                </SelectItem>
              )
            })}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  )
}

function BlockSelect({
  value,
  onChange,
  blocks,
  placeholder,
  invalid,
}: {
  value: string
  onChange: (blockId: string) => void
  blocks: BlockListItem[]
  placeholder: string
  invalid: boolean
}) {
  const items = useMemo(() => {
    const map: Record<string, string> = {}
    for (const block of blocks) {
      map[block.id] = block.name
    }
    return map
  }, [blocks])

  return (
    <Select
      value={value === "" ? null : value}
      items={items}
      onValueChange={(next) => {
        if (next !== null) onChange(next)
      }}
    >
      <SelectTrigger
        aria-invalid={invalid}
        className="h-10 w-full rounded-[10px] border-[#C7D2C9] bg-white px-3 text-[13px]"
      >
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent className="z-[60] max-h-60">
        {blocks.map((block) => (
          <SelectItem key={block.id} value={block.id}>
            {block.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

export function ChartDrawer({
  open,
  onOpenChange,
  farmId,
  chart,
  metrics,
  blocks,
  todayIso,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string
  chart: DashboardChart | null
  metrics: MetricOption[]
  blocks: BlockListItem[]
  todayIso: string
}) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const queryClient = useQueryClient()

  const [title, setTitle] = useState("")
  const [metric1, setMetric1] = useState("")
  const [block1, setBlock1] = useState("")
  const [metric2, setMetric2] = useState("")
  const [block2, setBlock2] = useState("")
  const [preset, setPreset] = useState<RangePreset>("last_30d")
  const [fromDate, setFromDate] = useState("")
  const [toDate, setToDate] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const metricsByCode = useMemo(() => {
    const map = new Map<string, MetricOption>()
    for (const metric of metrics) {
      map.set(metric.code, metric)
    }
    return map
  }, [metrics])

  const sortedBlocks = useMemo(() => {
    const selectedIds = new Set([block1, block2].filter((id) => id !== ""))
    return blocks
      .filter((block) => block.status !== "archived" || selectedIds.has(block.id))
      .sort((left, right) => left.name.localeCompare(right.name, lang))
  }, [blocks, block1, block2, lang])

  useEffect(() => {
    if (!open) return
    if (chart === null) {
      setTitle("")
      setMetric1("")
      setBlock1("")
      setMetric2("")
      setBlock2("")
      setPreset("last_30d")
      setFromDate(shiftIsoDate(todayIso, -29))
      setToDate(todayIso)
    } else {
      const s0 = chart.series[0]
      const s1 = chart.series[1]
      setTitle(chart.title)
      setMetric1(s0?.metric ?? "")
      setBlock1(s0?.block_id ?? "")
      setMetric2(s1?.metric ?? "")
      setBlock2(s1?.block_id ?? "")
      setPreset(chart.range.preset)
      setFromDate(chart.range.from ?? shiftIsoDate(todayIso, -29))
      setToDate(chart.range.to ?? todayIso)
    }
    setErrors({})
    setFormError(null)
  }, [open, chart, todayIso])

  const metric1Def = metricsByCode.get(metric1)
  const metric2Def = metricsByCode.get(metric2)
  const needsBlock1 = metric1Def?.scope === "block"
  const needsBlock2 = metric2 !== "" && metric2Def?.scope === "block"

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const next: Record<string, string> = {}

    if (title.trim() === "") {
      next.title = "dashboards.errors.titleRequired"
    }
    if (metric1 === "") {
      next.series0_metric = "dashboards.errors.metricRequired"
    } else if (metric1Def !== undefined && !metric1Def.available) {
      next.series0_metric = "dashboards.errors.metricUnavailable"
    }
    if (needsBlock1 && block1 === "") {
      next.series0_block = "dashboards.errors.blockRequired"
    }
    if (metric2 !== "") {
      if (metric2Def !== undefined && !metric2Def.available) {
        next.series1_metric = "dashboards.errors.metricUnavailable"
      }
      if (needsBlock2 && block2 === "") {
        next.series1_block = "dashboards.errors.blockRequired"
      }
    }
    if (preset === "custom") {
      if (fromDate === "") next.from = "dashboards.errors.datesRequired"
      if (toDate === "") next.to = "dashboards.errors.datesRequired"
      if (fromDate !== "" && toDate !== "" && fromDate > toDate) {
        next.to = "dashboards.errors.rangeInvalid"
      }
    }

    setErrors(next)
    setFormError(null)
    if (Object.keys(next).length > 0) return

    const series: ChartSeriesSpec[] = [
      {
        metric: metric1,
        block_id: needsBlock1 ? block1 : null,
      },
    ]
    if (metric2 !== "") {
      series.push({
        metric: metric2,
        block_id: needsBlock2 ? block2 : null,
      })
    }

    const payload: DashboardChartPayload = {
      title: title.trim(),
      series,
      range:
        preset === "custom"
          ? { preset, from: fromDate, to: toDate }
          : { preset, from: null, to: null },
    }

    setSaving(true)
    try {
      if (chart === null) {
        await apiSend<DashboardChart>(
          "POST",
          `/v1/farms/${farmId}/dashboard-charts`,
          payload,
        )
      } else {
        await apiSend<DashboardChart>(
          "PATCH",
          `/v1/farms/${farmId}/dashboard-charts/${chart.id}`,
          payload,
          { "If-Match": String(chart.version) },
        )
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dashboard-charts", farmId] }),
        queryClient.invalidateQueries({ queryKey: ["series", farmId] }),
      ])
      setSaving(false)
      onOpenChange(false)
    } catch (error) {
      setSaving(false)
      const parsed = dashboardErrorState(error)
      setErrors(parsed.fields)
      setFormError(parsed.form)
    }
  }

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("dashboards.crumb")}
      title={t(chart === null ? "dashboards.drawerNewTitle" : "dashboards.drawerEditTitle")}
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            className={outlineBtn}
            onClick={() => onOpenChange(false)}
          >
            {t("dashboards.cancel")}
          </button>
          <button
            type="submit"
            form={FORM_ID}
            className={`${primaryBtn} disabled:opacity-60`}
            disabled={saving}
          >
            {t("dashboards.save")}
          </button>
        </div>
      }
    >
      <form
        id={FORM_ID}
        className="flex flex-col gap-4"
        onSubmit={(event) => void onSubmit(event)}
      >
        <label className="block">
          <FieldLabel label={t("dashboards.fieldTitle")} tag="required" />
          <input
            className={fieldClass}
            value={title}
            placeholder={t("dashboards.fieldTitlePlaceholder")}
            aria-invalid={errors.title !== undefined}
            onChange={(event) => setTitle(event.target.value)}
          />
          <FieldError message={errors.title} />
        </label>

        <div>
          <FieldLabel label={t("dashboards.value1")} tag="required" />
          <MetricSelect
            value={metric1}
            onChange={(nextCode) => {
              setMetric1(nextCode)
              const def = metricsByCode.get(nextCode)
              if (def?.scope !== "block") setBlock1("")
            }}
            metrics={metrics}
            placeholder={t("dashboards.chooseMetric")}
            invalid={errors.series0_metric !== undefined}
          />
          <FieldError message={errors.series0_metric} />
        </div>

        {needsBlock1 ? (
          <div>
            <FieldLabel label={t("dashboards.block")} tag="required" />
            <BlockSelect
              value={block1}
              onChange={setBlock1}
              blocks={sortedBlocks}
              placeholder={t("dashboards.chooseBlock")}
              invalid={errors.series0_block !== undefined}
            />
            <FieldError message={errors.series0_block} />
          </div>
        ) : null}

        <div>
          <FieldLabel label={t("dashboards.value2")} tag="optional" />
          <MetricSelect
            value={metric2}
            onChange={(nextCode) => {
              setMetric2(nextCode)
              const def = metricsByCode.get(nextCode)
              if (nextCode === "" || def?.scope !== "block") setBlock2("")
            }}
            metrics={metrics}
            optional
            placeholder={t("dashboards.chooseMetricOptional")}
            invalid={errors.series1_metric !== undefined}
          />
          <FieldError message={errors.series1_metric} />
        </div>

        {needsBlock2 ? (
          <div>
            <FieldLabel label={t("dashboards.block2")} tag="required" />
            <BlockSelect
              value={block2}
              onChange={setBlock2}
              blocks={sortedBlocks}
              placeholder={t("dashboards.chooseBlock")}
              invalid={errors.series1_block !== undefined}
            />
            <FieldError message={errors.series1_block} />
          </div>
        ) : null}

        <FieldError message={errors.series} />

        <div>
          <FieldLabel label={t("dashboards.dateRange")} tag="required" />
          <div className="flex flex-wrap gap-2">
            {RANGE_PRESETS.map((item) => (
              <ChoiceChip
                key={item}
                selected={preset === item}
                onClick={() => setPreset(item)}
              >
                {t(`dashboards.ranges.${item}`)}
              </ChoiceChip>
            ))}
          </div>
          <FieldError message={errors.range} />
        </div>

        {preset === "custom" ? (
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <FieldLabel label={t("dashboards.from")} tag="required" />
              <DateInput
                dir="ltr"
                lang="en"
                className={fieldClass}
                value={fromDate}
                aria-invalid={errors.from !== undefined}
                onChange={(event) => setFromDate(event.target.value)}
              />
              <FieldError message={errors.from} />
            </label>
            <label className="block">
              <FieldLabel label={t("dashboards.to")} tag="required" />
              <DateInput
                dir="ltr"
                lang="en"
                className={fieldClass}
                value={toDate}
                aria-invalid={errors.to !== undefined}
                onChange={(event) => setToDate(event.target.value)}
              />
              <FieldError message={errors.to} />
            </label>
          </div>
        ) : null}

        {formError !== null ? <FieldError message={formError} /> : null}
      </form>
    </Drawer>
  )
}
