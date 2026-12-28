import type { ApiError } from "../../lib/api"

const CODES: Record<string, string> = {
  "records.range_invalid": "exports.errors.dates",
  "records.range_too_long": "exports.errors.tooLong",
  "export.not_a_pivot": "exports.errors.notPivot",
  "export.email_invalid": "exports.errors.email",
  "export.subject_required": "exports.errors.subject",
  "access.denied": "exports.errors.denied",
}

export function exportErrorKey(error: ApiError | null): string {
  if (error === null) return "exports.errors.failed"
  const field = Object.values(error.fields).find((code) => code in CODES)
  return CODES[field ?? error.code] ?? "exports.errors.failed"
}
