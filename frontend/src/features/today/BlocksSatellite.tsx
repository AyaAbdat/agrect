import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router"
import { SatelliteMap, type MapPoint } from "../../components/map/SatelliteMap"
import type { GeoPolygon } from "../../components/map/geometry"
import { apiGet } from "../../lib/api"
import type { AlertList } from "../alerts/types"
import type { BlockListItem } from "../blocks/types"
import type { CaptureListOut } from "../captures/types"

export const MARKER_COLORS = { alert: "#DC2626", notice: "#D97706", capture: "#2563EB" } as const
type MarkerKind = keyof typeof MARKER_COLORS

/** Middle of an outline (mean of its ring), good enough to pin a marker on a block. */
function centre(outline: GeoPolygon | null): [number, number] | null {
  const ring = outline?.coordinates[0]
  if (ring === undefined || ring.length === 0) return null
  const points = ring.length > 1 ? ring.slice(0, -1) : ring
  const lon = points.reduce((sum, p) => sum + p[0], 0) / points.length
  const lat = points.reduce((sum, p) => sum + p[1], 0) / points.length
  return [lat, lon]
}

export type BlockMarks = Record<MarkerKind, number>

/**
 * Open alerts (critical and warning = red), notifications (info alerts = amber) and captures
 * waiting for review (blue) per block, for the Today satellite view (build 3, D-141).
 */
export function useBlockMarks(farmId: string) {
  const alertsQuery = useQuery({
    queryKey: ["alerts", farmId, "list", "all"],
    queryFn: () => apiGet<AlertList>(`/v1/farms/${farmId}/alerts`),
  })
  const capturesQuery = useQuery({
    queryKey: ["captures", farmId, "pending"],
    queryFn: () => apiGet<CaptureListOut>(`/v1/farms/${farmId}/captures?review_status=pending`),
  })
  const marks = new Map<string, BlockMarks>()
  const add = (blockId: string | null, kind: MarkerKind) => {
    if (blockId === null) return
    const row = marks.get(blockId) ?? { alert: 0, notice: 0, capture: 0 }
    row[kind] += 1
    marks.set(blockId, row)
  }
  for (const alert of alertsQuery.data?.alerts ?? []) {
    if (alert.state === "resolved") continue
    add(alert.block_id, alert.severity === "info" ? "notice" : "alert")
  }
  for (const capture of capturesQuery.data?.captures ?? []) add(capture.block_id, "capture")
  return { marks, loading: alertsQuery.isLoading || capturesQuery.isLoading }
}

export function BlocksSatellite({
  farmId,
  blocks,
  onOpenAlerts,
}: {
  farmId: string
  blocks: BlockListItem[]
  onOpenAlerts: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { marks } = useBlockMarks(farmId)
  // Small offsets so the markers of one block sit side by side, not on top of each other.
  const step = 0.00012
  const points: MapPoint[] = blocks.flatMap((block) => {
    const at = centre(block.outline)
    const row = marks.get(block.id)
    if (at === null || row === undefined) return []
    const kinds = (["alert", "notice", "capture"] as const).filter((kind) => row[kind] > 0)
    return kinds.map((kind, index) => ({
      id: `${kind}:${block.id}`,
      lat: at[0],
      lon: at[1] + (index - (kinds.length - 1) / 2) * step,
      color: MARKER_COLORS[kind],
      label: `${block.name} · ${t(`today.marker.${kind}`, { count: row[kind] })}`,
    }))
  })
  const counts = { alert: 0, notice: 0, capture: 0 }
  for (const row of marks.values()) {
    counts.alert += row.alert
    counts.notice += row.notice
    counts.capture += row.capture
  }
  return (
    <div className="mt-3 flex flex-col gap-2">
      <div className="overflow-hidden rounded-xl" data-testid="today-satellite">
        <SatelliteMap
          height={320}
          blocks={blocks.map((block) => ({ id: block.id, name: block.name, outline: block.outline }))}
          showFarmBorder
          points={points}
          onBlockClick={(id) => void navigate(`/blocks/${id}/overview`)}
          onPointClick={(id) => {
            const [kind, blockId] = id.split(":")
            if (kind === "capture") void navigate(`/blocks/${blockId}/journal`)
            else onOpenAlerts()
          }}
        />
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-mut">
        {(["alert", "notice", "capture"] as const).map((kind) => (
          <li key={kind} className="flex items-center gap-1.5">
            <span className="inline-block size-2.5 rounded-full" style={{ backgroundColor: MARKER_COLORS[kind] }} />
            {t(`today.legend.${kind}`)} <bdi className="font-semibold text-text">{counts[kind]}</bdi>
          </li>
        ))}
      </ul>
    </div>
  )
}
