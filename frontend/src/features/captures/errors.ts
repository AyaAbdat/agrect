import { ApiError } from "../../lib/api"

const CAPTURE_ERRORS: Record<string, string> = {
  "capture.file_type": "captures.errors.fileType",
  "capture.file_too_large": "captures.errors.fileTooLarge",
  "capture.file_required": "captures.errors.fileRequired",
  "capture.text_required": "captures.errors.textRequired",
  "capture.category_required": "captures.errors.categoryRequired",
  "capture.genset_problem_needs_genset": "captures.errors.gensetNeedsGenset",
  "capture.kind_required": "captures.errors.save",
  "capture.location_incomplete": "captures.errors.location",
  "capture.lat_out_of_range": "captures.errors.location",
  "capture.lon_out_of_range": "captures.errors.location",
  "capture.accuracy_invalid": "captures.errors.location",
  "capture.not_found": "captures.errors.notFound",
  "capture.file_not_found": "captures.mediaError",
  "conflict.version": "captures.errors.conflict",
  "conflict.version_required": "captures.errors.conflict",
}

const CODE_TO_FIELD: Record<string, string> = {
  "capture.file_type": "file",
  "capture.file_too_large": "file",
  "capture.file_required": "file",
  "capture.text_required": "caption",
  "capture.category_required": "category",
}

export function captureErrorKey(code: string): string {
  return CAPTURE_ERRORS[code] ?? "captures.errors.save"
}

export function captureErrorState(error: unknown): {
  form: string | null
  fields: Record<string, string>
  conflict: boolean
} {
  if (!(error instanceof ApiError)) {
    return { form: "captures.errors.save", fields: {}, conflict: false }
  }
  if (
    error.status === 409 ||
    error.status === 412 ||
    error.status === 428 ||
    error.code === "conflict.version" ||
    error.code === "conflict.version_required"
  ) {
    return { form: "captures.errors.conflict", fields: {}, conflict: true }
  }
  const fields: Record<string, string> = {}
  for (const [field, code] of Object.entries(error.fields)) {
    const leaf = field.split(".").pop() ?? field
    const mappedField = leaf === "text" ? "caption" : leaf
    fields[mappedField] = captureErrorKey(code)
  }
  if (Object.keys(fields).length > 0) {
    return { form: null, fields, conflict: false }
  }
  const inferredField = CODE_TO_FIELD[error.code]
  if (inferredField !== undefined) {
    return { form: null, fields: { [inferredField]: captureErrorKey(error.code) }, conflict: false }
  }
  return { form: captureErrorKey(error.code), fields: {}, conflict: false }
}
