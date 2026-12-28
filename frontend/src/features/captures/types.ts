export type CaptureKind = "photo" | "voice" | "text"

export type CaptureCategory =
  | "pests_disease"
  | "crop"
  | "irrigation"
  | "weather"
  | "equipment"
  | "labour"
  | "harvest"
  | "genset_problem"

/** Every category but genset_problem, which is offered only on a pivot block with a genset (D-128). */
export const CAPTURE_CATEGORIES: CaptureCategory[] = [
  "pests_disease",
  "crop",
  "irrigation",
  "weather",
  "equipment",
  "labour",
  "harvest",
]

export type CaptureReviewStatus = "pending" | "reviewed"

export type CaptureItem = {
  id: string
  block_id: string | null
  row: string | null
  position: string | null
  lat?: string | null
  lon?: string | null
  accuracy_m?: string | null
  category: CaptureCategory
  kind: CaptureKind
  caption: string | null
  review_status: CaptureReviewStatus
  has_file: boolean
  mime?: string | null
  bytes?: number | null
  sha256?: string | null
  created_by?: string
  created_at?: string
  reviewed_at?: string | null
  reviewed_by?: string | null
  version: number
}

export type CaptureListOut = {
  captures: CaptureItem[]
}

export function isWaitingForReview(status: CaptureReviewStatus | null | undefined): boolean {
  return status === "pending"
}

export function captureCategoryKey(category: CaptureCategory): string {
  return `captures.categories.${category}`
}
