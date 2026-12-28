import { useTranslation } from "react-i18next"
import { SatelliteMap, type MarkerPosition } from "../../components/map/SatelliteMap"
import type { BlockListItem } from "../blocks/types"
import { toPosition, type CapturePoint } from "./location"

const PIN_COLOR = "#DC2626"

/** Satellite map with the capture's pin; clicking places or moves it when onPlace is given. */
export default function CaptureMap({
  point,
  blocks,
  chosenBlockId,
  onPlace,
}: {
  point: CapturePoint | null
  blocks: BlockListItem[]
  chosenBlockId: string | null
  onPlace?: (value: MarkerPosition) => void
}) {
  const { t } = useTranslation()
  const position = point === null ? null : toPosition(point)
  const chosen = blocks.find((block) => block.id === chosenBlockId)
  return (
    <SatelliteMap
      height={240}
      blocks={blocks.map((block) => ({ id: block.id, name: block.name, outline: block.outline }))}
      points={
        position === null
          ? []
          : [{ id: "capture", ...position, color: PIN_COLOR, label: t("captures.location.point") }]
      }
      focus={position}
      fitTo={position === null ? (chosen?.outline ?? null) : null}
      onMapClick={onPlace}
    />
  )
}
