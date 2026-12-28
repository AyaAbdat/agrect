import { formatNumber } from "../../lib/format"
import type { CaptureItem } from "./types"

/** A point added to a capture (D-135). accuracy_m is null when it was placed by hand. */
export type CapturePoint = { lat: string; lon: string; accuracy_m: string | null }

export function pointOf(capture: CaptureItem | null): CapturePoint | null {
  if (capture === null || capture.lat == null || capture.lon == null) return null
  return { lat: capture.lat, lon: capture.lon, accuracy_m: capture.accuracy_m ?? null }
}

export function toPosition(point: CapturePoint): { lat: number; lon: number } {
  return { lat: Number(point.lat), lon: Number(point.lon) }
}

export function directionsUrl(point: CapturePoint): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${point.lat},${point.lon}`
}

export function accuracyText(accuracyM: string, lang: string): string {
  return formatNumber(Number(accuracyM), 0, lang)
}
