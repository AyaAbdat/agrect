import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { canAdd } from "../../lib/access"
import { crumbClass, sectionLabelClass } from "../../lib/navStyles"
import { cn } from "../../lib/utils"
import { ErrorRow, LoadingRow } from "../blocks/Status"
import type { BlockDetail } from "../blocks/types"
import { usePivot } from "./api"
import { CircleStep } from "./CircleStep"
import { PivotStep, SpeedsStep, SprinklersStep } from "./PivotSteps"
import { SowingStep } from "./SowingStep"
import { Field, cardClass, inputClass } from "./ui"

export const PIVOT_STEPS = [
  { id: 1, key: "circle" },
  { id: 2, key: "pivot" },
  { id: 3, key: "speeds" },
  { id: 4, key: "sowing" },
  { id: 5, key: "sprinklers" },
] as const

export type StepProps = {
  block: BlockDetail
  /** Sent with registry writes when the block is already complete. */
  reason: string
  goNext: () => void
  goBack: () => void
}

function stepOf(blockId: string | undefined, raw: string | null): number {
  if (blockId === undefined) return 1
  const parsed = Number(raw ?? "1")
  return Number.isInteger(parsed) && parsed >= 1 && parsed <= PIVOT_STEPS.length ? parsed : 1
}

function Stepper({ step, onStep }: { step: number; onStep: (step: number) => void }) {
  const { t } = useTranslation()
  return (
    <nav className="hidden w-[220px] shrink-0 rounded-2xl border border-line bg-white p-3 lg:block">
      <p className={sectionLabelClass}>{t("pivots.wizard.label")}</p>
      <ol className="flex flex-col gap-1">
        {PIVOT_STEPS.map((item) => {
          const state = item.id === step ? "current" : item.id < step ? "done" : "future"
          const content = (
            <>
              <span
                className={cn(
                  "flex size-6 shrink-0 items-center justify-center rounded-full text-[12px] font-bold",
                  state === "future" ? "border border-[#D1D5DB] text-mut" : "bg-pri text-white",
                )}
              >
                {item.id}
              </span>
              <span>{t(`pivots.steps.${item.key}`)}</span>
            </>
          )
          const row = cn(
            "flex min-h-11 w-full items-center gap-2 rounded-lg px-2 text-start text-[13px]",
            state === "current" ? "bg-mint font-semibold text-pri" : "font-medium",
            state === "future" ? "text-mut" : "",
          )
          return (
            <li key={item.id}>
              {state === "done" ? (
                <button type="button" className={row} onClick={() => onStep(item.id)}>
                  {content}
                </button>
              ) : (
                <div className={row}>{content}</div>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

/** New pivot block: circle -> pivot -> speeds -> sowing -> sprinklers (optional). */
export function PivotWizardPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { blockId } = useParams()
  const [params] = useSearchParams()
  const { access } = useAuth()
  const step = stepOf(blockId, params.get("step"))
  const [reason, setReason] = useState("")
  const allowed = canAdd(access, "blocks_maps") && canAdd(access, "pivots_gensets")
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined && allowed,
  })
  // Loaded here so later steps open with the settings already in the cache.
  usePivot(blockId, blockId !== undefined && allowed)
  const block = blockQuery.data
  const current = PIVOT_STEPS[step - 1] ?? PIVOT_STEPS[0]

  if (!allowed) {
    // Without add access to both parts nothing of the flow is shown (no stepper, no fields).
    return (
      <div className="flex flex-col gap-4 lg:gap-5">
        <header>
          <p className={crumbClass}>{t("pivots.wizard.crumbNew")}</p>
          <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">{t("pivots.wizard.label")}</h1>
        </header>
        <p className={cn(cardClass, "text-[13px]")}>{t("pivots.noAccess")}</p>
      </div>
    )
  }

  if (block !== undefined && block.irrigation_kind !== "pivot") {
    return <Navigate to={`/blocks/${block.id}/edit`} replace />
  }

  function goStep(next: number) {
    if (blockId === undefined) return
    void navigate(`/blocks/${blockId}/pivot-setup?step=${next}`)
  }

  function goBack() {
    if (step <= 1) {
      void navigate(blockId === undefined ? "/blocks" : `/blocks/${blockId}/overview`)
      return
    }
    goStep(step - 1)
  }

  let body
  if (blockId !== undefined && blockQuery.isPending) {
    body = (
      <section className={cn(cardClass, "flex-1")}>
        <LoadingRow />
      </section>
    )
  } else if (blockId !== undefined && (blockQuery.isError || block === undefined)) {
    body = (
      <section className={cn(cardClass, "flex-1")}>
        <ErrorRow onRetry={() => void blockQuery.refetch()} />
      </section>
    )
  } else if (step === 1 || block === undefined) {
    body = <CircleStep block={block ?? null} reason={reason} goBack={goBack} />
  } else {
    const props: StepProps = { block, reason, goNext: () => goStep(step + 1), goBack }
    body =
      step === 2 ? (
        <PivotStep {...props} />
      ) : step === 3 ? (
        <SpeedsStep {...props} />
      ) : step === 4 ? (
        <SowingStep {...props} />
      ) : (
        <SprinklersStep {...props} />
      )
  }

  return (
    <div className="flex flex-col gap-4 lg:gap-5">
      <header>
        <p className={crumbClass}>
          {block === undefined
            ? t("pivots.wizard.crumbNew")
            : t("pivots.wizard.crumbEdit", { name: block.name })}
        </p>
        <h1 className="text-[22px] font-bold leading-tight lg:text-[24px]">
          {t(`pivots.wizard.titles.${current.key}`)}
        </h1>
        <p className="mt-1 text-[13px] text-mut">
          {t("pivots.wizard.stepOf", {
            n: step,
            total: PIVOT_STEPS.length,
            name: t(`pivots.steps.${current.key}`),
          })}
        </p>
      </header>
      {block?.status === "complete" ? (
        <div className="max-w-[480px]">
          <Field label={t("blocks.reason")} tag="required">
            <input
              className={inputClass}
              value={reason}
              maxLength={500}
              autoComplete="off"
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
        </div>
      ) : null}
      <div className="flex items-start gap-4">
        <Stepper step={step} onStep={goStep} />
        <div className="min-w-0 flex-1">{body}</div>
      </div>
    </div>
  )
}
