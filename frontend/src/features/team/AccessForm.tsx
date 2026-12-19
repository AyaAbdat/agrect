import { useTranslation } from "react-i18next"
import { Coins } from "lucide-react"
import { Switch } from "../../components/Modal"
import {
  ACTIONS,
  INVITE_JOBS,
  JOB_PRESETS,
  MONEY,
  PARTS,
  type Action,
  type Money,
  type Part,
} from "../../lib/access"
import { ChoiceChip, FieldError, FieldLabel } from "../weather/ui"

export type AccessValues = {
  job: string
  parts: Part[]
  all_blocks: boolean
  block_ids: string[]
  can_add: boolean
  actions: Action[]
  money: Money[]
}

export function emptyAccess(): AccessValues {
  return { job: "", parts: [], all_blocks: true, block_ids: [], can_add: false, actions: [], money: [] }
}

function toggle<T>(list: T[], item: T, on: boolean): T[] {
  return on ? (list.includes(item) ? list : [...list, item]) : list.filter((value) => value !== item)
}

function SwitchRow({
  title,
  hint,
  checked,
  onChange,
}: {
  title: string
  hint: string
  checked: boolean
  onChange: (next: boolean) => void
}) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-line py-2.5 last:border-b-0">
      <div className="min-w-0">
        <p className={`text-[13px] font-semibold ${checked ? "text-text" : "text-mut"}`}>{title}</p>
        <p className="text-[12px] text-mut">{hint}</p>
      </div>
      <Switch checked={checked} onChange={onChange} label={title} />
    </div>
  )
}

function SwitchGrid<T extends string>({
  items,
  selected,
  onChange,
  prefix,
}: {
  items: readonly T[]
  selected: T[]
  onChange: (next: T[]) => void
  prefix: string
}) {
  const { t } = useTranslation()
  const half = Math.ceil(items.length / 2)
  const columns = [items.slice(0, half), items.slice(half)]
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {columns.map((column, index) => (
        <div key={index} className="rounded-xl border border-line px-3">
          {column.map((item) => (
            <SwitchRow
              key={item}
              title={t(`${prefix}.${item}.title`)}
              hint={t(`${prefix}.${item}.hint`)}
              checked={selected.includes(item)}
              onChange={(on) => onChange(toggle(selected, item, on))}
            />
          ))}
        </div>
      ))}
    </div>
  )
}

/** Job, blocks, view/add, the 8 parts, actions and the 4 money switches (D-TI-02 / D-TI-05). */
export function AccessForm({
  values,
  onChange,
  blocks,
  errors,
}: {
  values: AccessValues
  onChange: (next: AccessValues) => void
  blocks: { id: string; name: string }[]
  errors: Record<string, string>
}) {
  const { t } = useTranslation()
  function set(patch: Partial<AccessValues>) {
    onChange({ ...values, ...patch })
  }
  function pickJob(job: string) {
    const preset = JOB_PRESETS[job]
    set(preset !== undefined ? { job, parts: [...preset.parts], can_add: preset.can_add } : { job })
  }
  return (
    <div className="flex flex-col gap-4">
      <div>
        <FieldLabel label={t("access.job")} tag="required" />
        <div className="flex flex-wrap gap-2">
          {INVITE_JOBS.map((job) => (
            <ChoiceChip key={job} selected={values.job === job} onClick={() => pickJob(job)}>
              {t(`team.roles.${job}`)}
            </ChoiceChip>
          ))}
        </div>
        <p className="mt-1.5 text-[12px] text-mut">{t("access.jobHint")}</p>
        <FieldError message={errors.job} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <FieldLabel label={t("access.blocks")} />
          <div className="flex flex-wrap gap-2">
            <ChoiceChip selected={values.all_blocks} onClick={() => set({ all_blocks: true })}>
              {t("access.allBlocks")}
            </ChoiceChip>
            <ChoiceChip selected={!values.all_blocks} onClick={() => set({ all_blocks: false })}>
              {t("access.chooseBlocks")}
            </ChoiceChip>
          </div>
        </div>
        <div>
          <FieldLabel label={t("access.mode")} />
          <div className="flex flex-wrap gap-2">
            <ChoiceChip selected={!values.can_add} onClick={() => set({ can_add: false })}>
              {t("access.viewOnly")}
            </ChoiceChip>
            <ChoiceChip selected={values.can_add} onClick={() => set({ can_add: true })}>
              {t("access.viewAdd")}
            </ChoiceChip>
          </div>
        </div>
      </div>
      {!values.all_blocks ? (
        <div>
          {blocks.length === 0 ? (
            <p className="text-[12px] text-mut">{t("access.noBlocks")}</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {blocks.map((block) => (
                <ChoiceChip
                  key={block.id}
                  selected={values.block_ids.includes(block.id)}
                  onClick={() =>
                    set({
                      block_ids: toggle(values.block_ids, block.id, !values.block_ids.includes(block.id)),
                    })
                  }
                >
                  {block.name}
                </ChoiceChip>
              ))}
            </div>
          )}
          <FieldError message={errors.block_ids} />
        </div>
      ) : null}
      <div>
        <p className="mb-2 text-[13px] font-semibold">{t("access.whatTheySee")}</p>
        <SwitchGrid items={PARTS} selected={values.parts} onChange={(parts) => set({ parts })} prefix="access.parts" />
      </div>
      <div>
        <p className="mb-2 text-[13px] font-semibold">{t("access.actionsTitle")}</p>
        <SwitchGrid
          items={ACTIONS}
          selected={values.actions}
          onChange={(actions) => set({ actions })}
          prefix="access.actions"
        />
      </div>
      <div>
        <p className="mb-2 flex items-center gap-2 text-[13px] font-semibold">
          <Coins className="size-4" aria-hidden="true" />
          {t("access.money")}
          <span className="rounded-full bg-[#F3F4F6] px-2 py-0.5 text-[12px] font-semibold text-mut">
            {t("access.hiddenByDefault")}
          </span>
        </p>
        <SwitchGrid items={MONEY} selected={values.money} onChange={(money) => set({ money })} prefix="access.moneyKinds" />
      </div>
    </div>
  )
}

export function accessErrors(values: AccessValues): Record<string, string> {
  const found: Record<string, string> = {}
  if (values.job === "") found.job = "access.errors.jobRequired"
  if (!values.all_blocks && values.block_ids.length === 0) found.block_ids = "access.errors.blocksRequired"
  return found
}

/** Short "can see" summary for the People table. */
export function canSeeSummary(parts: string[], t: (key: string) => string): string {
  if (parts.length === PARTS.length) return t("access.allOfFarm")
  if (parts.length === 0) return t("access.nothing")
  return parts.map((part) => t(`access.parts.${part}.title`)).join(", ")
}
