import { ApiError } from "../../lib/api"

export type PlanErrorState = {
  form: string | null
  fields: Record<string, string>
  conflict: boolean
}

const CODE_KEYS: Record<string, string> = {
  "conflict.version": "plans.errors.conflict",
  "conflict.version_required": "plans.errors.conflict",
  "crop_plan.reason_required": "plans.errors.reasonRequired",
  "plans.reason_required": "plans.errors.reasonRequired",
  "crop_plan.already_exists": "plans.errors.alreadyExists",
  "crop_plan.no_last_season": "plans.errors.noLastSeason",
  "crop_plan.no_crop": "plans.errors.noCrop",
  "crop_plan.no_stages": "plans.errors.noStages",
  "crop_plan.invalid_number": "plans.errors.invalidNumber",
  "crop_plan.week_not_found": "plans.errors.weekNotFound",
  "crop_plan.not_found": "plans.errors.notFound",
}

export function planErrorKey(code: string): string {
  return CODE_KEYS[code] ?? "plans.errors.save"
}

export function planErrorState(error: unknown): PlanErrorState {
  if (!(error instanceof ApiError)) {
    return { form: "plans.errors.save", fields: {}, conflict: false }
  }
  const conflict =
    error.status === 409 ||
    error.status === 428 ||
    error.code === "conflict.version" ||
    error.code === "conflict.version_required"
  if (conflict) {
    return { form: "plans.errors.conflict", fields: {}, conflict: true }
  }
  const fields: Record<string, string> = {}
  for (const [field, code] of Object.entries(error.fields)) {
    fields[field] = planErrorKey(code)
  }
  if (Object.keys(fields).length > 0) {
    return { form: null, fields, conflict: false }
  }
  return { form: planErrorKey(error.code), fields: {}, conflict: false }
}
