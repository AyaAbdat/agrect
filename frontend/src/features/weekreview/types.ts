import type { SourceKind } from "../journal/types"

export type WeekReviewSource = SourceKind

export type WeekReviewMetric = {
  value: string | null
  unit: string | null
  source: WeekReviewSource | null
}

export type WeekReviewBlockRef = {
  id: string
  name: string
}

export type WeekReviewStage = {
  code: string
  names: Record<string, string>
  date: string
  source: WeekReviewSource
}

export type WeekReviewStages = {
  confirmed: WeekReviewStage[]
  next_predicted: WeekReviewStage | null
}

export type WeekReviewWater = {
  irrigation_mm: WeekReviewMetric
  irrigation_m3: WeekReviewMetric
  crop_water_use_mm: WeekReviewMetric
  rain_mm: WeekReviewMetric
  water_left_mm: WeekReviewMetric
  water_left_pct_taw: WeekReviewMetric
  irrigate_soon_days: WeekReviewMetric
}

export type WeekReviewFarmWater = {
  irrigation_m3: WeekReviewMetric
  rain_mm: WeekReviewMetric
}

export type WeekReviewHarvest = {
  kg: WeekReviewMetric
  kg_ha: WeekReviewMetric
}

export type WeekReviewBlock = {
  block: WeekReviewBlockRef
  water: WeekReviewWater
  stages: WeekReviewStages
  harvest: WeekReviewHarvest
}

export type WeekReviewFarmTotals = {
  water: WeekReviewFarmWater
  harvest: WeekReviewHarvest
}

export type WeekReviewSnapshot = {
  week_start: string
  week_end: string
  blocks: WeekReviewBlock[]
  farm: WeekReviewFarmTotals
}

export type WeekReviewBlockChange = {
  block_id: string
  values: Record<string, string | null>
}

export type WeekReviewChange = {
  blocks: WeekReviewBlockChange[]
  farm: Record<string, string | null>
}

export type WeekReviewResponse = WeekReviewSnapshot & {
  previous_week: WeekReviewSnapshot
  change: WeekReviewChange
}
