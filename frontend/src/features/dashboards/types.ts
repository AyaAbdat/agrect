export type MetricScope = "farm" | "block"

export type MetricGroup = "weather" | "soil_water" | "irrigation" | "harvest" | "pests"

export type MetricOption = {
  code: string
  group: MetricGroup | string
  unit: string | null
  scope: MetricScope
  available: boolean
}

export type SeriesSource =
  | "measured"
  | "estimated"
  | "calculated"
  | "entered"
  | "calculated_unverified"

export type SeriesPoint = {
  date: string
  value: string | number | null
  source: SeriesSource | null
}

export type SeriesResponse = {
  metric: string
  unit: string | null
  block_id: string | null
  date_from: string
  date_to: string
  points: SeriesPoint[]
}

export type RangePreset = "last_7d" | "last_30d" | "season" | "custom"

export type ChartSeriesSpec = {
  metric: string
  block_id: string | null
}

export type ChartRangeSpec = {
  preset: RangePreset
  from: string | null
  to: string | null
}

export type DashboardChart = {
  id: string
  farm_id?: string
  title: string
  series: ChartSeriesSpec[]
  range: ChartRangeSpec
  position: number
  version: number
  created_at?: string
  updated_at?: string
}

export type DashboardChartList = {
  charts: DashboardChart[]
}

export type DashboardChartPayload = {
  title: string
  series: ChartSeriesSpec[]
  range: ChartRangeSpec
}
