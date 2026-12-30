import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { outlineBtn, primaryBtn } from "../weather/ui"
import { planErrorState } from "./errors"
import type { CropPlanOut, CropPlanStart } from "./types"
import { seasonText, type SeasonStart } from "../seasons/seasons"

const START_OPTIONS: {
  id: CropPlanStart
  titleKey: string
  subKey: string
}[] = [
  {
    id: "stages",
    titleKey: "plans.cropPlan.create.stagesTitle",
    subKey: "plans.cropPlan.create.stagesSub",
  },
  {
    id: "copy_last",
    titleKey: "plans.cropPlan.create.copyLastTitle",
    subKey: "plans.cropPlan.create.copyLastSub",
  },
  {
    id: "empty",
    titleKey: "plans.cropPlan.create.emptyTitle",
    subKey: "plans.cropPlan.create.emptySub",
  },
]

function CreateCropPlanForm({
  blockId,
  seasonYear,
  onClose,
  onCreated,
}: {
  blockId: string
  seasonYear: number
  onClose: () => void
  onCreated: () => void
}) {
  const { t } = useTranslation()
  const [start, setStart] = useState<CropPlanStart>("stages")
  const [saving, setSaving] = useState(false)
  const [errorKey, setErrorKey] = useState<string | null>(null)

  async function submit() {
    setSaving(true)
    setErrorKey(null)
    try {
      await apiSend<CropPlanOut>("POST", `/v1/blocks/${blockId}/crop-plan`, {
        season_year: seasonYear,
        start,
      })
      onCreated()
      onClose()
    } catch (error: unknown) {
      const state = planErrorState(error)
      setErrorKey(state.form ?? Object.values(state.fields)[0] ?? "plans.errors.save")
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2" role="radiogroup" aria-label={t("plans.cropPlan.create.chooseStart")}>
        {START_OPTIONS.map((option) => {
          const selected = start === option.id
          return (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => setStart(option.id)}
              className={`flex flex-col gap-0.5 rounded-xl border p-3.5 text-start transition-colors ${
                selected
                  ? "border-pri bg-mint/40"
                  : "border-line bg-white hover:border-[#C7D2C9]"
              }`}
            >
              <span className="text-[13px] font-semibold text-text">
                {t(option.titleKey)}
              </span>
              <span className="text-[12px] text-mut">{t(option.subKey)}</span>
            </button>
          )
        })}
      </div>

      {errorKey !== null ? (
        <div
          role="alert"
          className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
        >
          {t(errorKey)}
        </div>
      ) : null}

      <div className="flex items-center justify-end gap-2 pt-2">
        <button type="button" className={outlineBtn} onClick={onClose} disabled={saving}>
          {t("plans.cancel")}
        </button>
        <button
          type="button"
          className={`${primaryBtn} disabled:opacity-60`}
          disabled={saving}
          onClick={() => void submit()}
        >
          {saving ? t("plans.saving") : t("plans.cropPlan.createAction")}
        </button>
      </div>
    </div>
  )
}

export function CreateCropPlanDrawer({
  open,
  onOpenChange,
  blockId,
  blockName,
  seasonStart,
  seasonYear,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  blockId: string
  blockName: string
  seasonStart?: SeasonStart
  seasonYear: number
  onCreated: () => void
}) {
  const { t } = useTranslation()
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={blockName}
      title={t("plans.cropPlan.createAction")}
      sub={t("plans.cropPlan.create.sub", {
        year: seasonStart === undefined ? String(seasonYear) : seasonText(seasonYear, seasonStart),
      })}
    >
      {open ? (
        <CreateCropPlanForm
          blockId={blockId}
          seasonYear={seasonYear}
          onClose={() => onOpenChange(false)}
          onCreated={onCreated}
        />
      ) : null}
    </Drawer>
  )
}
