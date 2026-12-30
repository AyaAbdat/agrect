import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useAuth } from "../../app/auth"
import { apiGet, apiSend } from "../../lib/api"
import { formatNumber } from "../../lib/format"
import {
  UNIT_HOURS,
  UNIT_MM,
  UNIT_RAD_SUM_J_CM2,
  UNIT_RADIATION_W_M2,
  UNIT_RH_PERCENT,
  UNIT_TEMP_C,
  UNIT_VPD_KPA,
  UNIT_WIND_M_S,
} from "../../lib/units"
import type { MeProfile } from "../settings/types"
import { asNumber, farmToday } from "./format"
import type { ForecastOut, NowOut } from "./types"

/** Weather values a person can pick for the Today card and the top bar (D-141). */
export type WeatherValueKey =
  | "temp"
  | "rh"
  | "wind"
  | "rain"
  | "et0"
  | "vpd"
  | "radiation"
  | "dewpoint"
  | "frost_h"
  | "rad_sum"

export type WeatherPlace = "today" | "strip"

export const WEATHER_VALUES_MAX = 5

type ValueDef = {
  key: WeatherValueKey
  /** Label on the Today card and in the Edit list. */
  labelKey: string
  /** Shorter label in the top bar. */
  shortKey: string
  unit: string
  digits: number
  desktopOnly?: boolean
}

export const WEATHER_VALUES: ValueDef[] = [
  { key: "temp", labelKey: "weather.now", shortKey: "top.outside", unit: UNIT_TEMP_C, digits: 1 },
  { key: "rh", labelKey: "weather.humidity", shortKey: "top.rh", unit: UNIT_RH_PERCENT, digits: 0 },
  { key: "wind", labelKey: "weather.wind", shortKey: "top.wind", unit: UNIT_WIND_M_S, digits: 1 },
  { key: "rain", labelKey: "weather.rainToday", shortKey: "weatherValues.rainShort", unit: UNIT_MM, digits: 1 },
  { key: "et0", labelKey: "weather.et0Today", shortKey: "weatherValues.et0Short", unit: UNIT_MM, digits: 2 },
  { key: "vpd", labelKey: "weather.vpd", shortKey: "weather.vpd", unit: UNIT_VPD_KPA, digits: 2 },
  { key: "radiation", labelKey: "weather.solar", shortKey: "top.radiation", unit: UNIT_RADIATION_W_M2, digits: 0 },
  { key: "dewpoint", labelKey: "weather.dewPoint", shortKey: "weatherValues.dewShort", unit: UNIT_TEMP_C, digits: 1 },
  { key: "frost_h", labelKey: "weather.frostHoursToday", shortKey: "weatherValues.frostShort", unit: UNIT_HOURS, digits: 0 },
  {
    key: "rad_sum",
    labelKey: "weatherValues.radSumToday",
    shortKey: "top.sumToday",
    unit: UNIT_RAD_SUM_J_CM2,
    digits: 0,
    desktopOnly: true,
  },
]

export const DEFAULT_VALUES: Record<WeatherPlace, WeatherValueKey[]> = {
  today: ["temp", "rh", "wind", "rain", "et0"],
  strip: ["temp", "rh", "wind", "radiation", "rad_sum"],
}

const KEYS = new Set<string>(WEATHER_VALUES.map((item) => item.key))

export function valueDef(key: WeatherValueKey): ValueDef {
  return WEATHER_VALUES.find((item) => item.key === key) as ValueDef
}

function raw(key: WeatherValueKey, now: NowOut | undefined, frost: number | null | undefined) {
  if (key === "frost_h") return frost ?? null
  if (now === undefined) return null
  const field: Record<Exclude<WeatherValueKey, "frost_h">, string | null | undefined> = {
    temp: now.temp_c,
    rh: now.rh_pct,
    wind: now.wind_ms,
    rain: now.rain_mm,
    et0: now.et0_mm,
    vpd: now.vpd_kpa,
    radiation: now.rad_wm2,
    dewpoint: now.dewpoint_c,
    rad_sum: now.rad_sum_jcm2_today,
  }
  return asNumber(field[key])
}

export type ShownValue = ValueDef & { value: string }

/** The person's picked values for a place, with what each shows now. */
export function useWeatherValues(farmId: string | null, timeZone: string | null, place: WeatherPlace, lang: string) {
  const { user } = useAuth()
  const nowQuery = useQuery({
    queryKey: ["weather", farmId, "now"],
    queryFn: () => apiGet<NowOut>(`/v1/farms/${farmId}/weather/now`),
    enabled: farmId !== null,
    refetchInterval: 10 * 60 * 1000,
  })
  const picked = pickedValues(user, place)
  const needsForecast = picked.includes("frost_h")
  const forecastQuery = useQuery({
    queryKey: ["weather", farmId, "forecast"],
    queryFn: () => apiGet<ForecastOut>(`/v1/farms/${farmId}/weather/forecast`),
    enabled: farmId !== null && needsForecast,
    refetchInterval: 10 * 60 * 1000,
  })
  const today = timeZone === null ? null : farmToday(timeZone)
  const frost = forecastQuery.data?.daily.find((day) => day.date === today)?.frost_h
  const values: ShownValue[] = picked.map((key) => {
    const def = valueDef(key)
    return { ...def, value: formatNumber(raw(key, nowQuery.data, frost), def.digits, lang) }
  })
  return { values, nowQuery }
}

export function pickedValues(user: MeProfile | null, place: WeatherPlace): WeatherValueKey[] {
  const saved = user?.weather_values?.[place]
  const list = (saved ?? DEFAULT_VALUES[place]).filter((key): key is WeatherValueKey => KEYS.has(key))
  return list.length > 0 ? list : DEFAULT_VALUES[place]
}

/** Saves a place's values on the person's profile (PATCH /v1/me with If-Match). */
export function useSaveWeatherValues() {
  const queryClient = useQueryClient()
  const { user } = useAuth()
  const [saving, setSaving] = useState(false)
  async function save(place: WeatherPlace, values: WeatherValueKey[]): Promise<boolean> {
    if (user === null) return false
    setSaving(true)
    try {
      const headers: Record<string, string> = {}
      if (user.version !== undefined) headers["If-Match"] = String(user.version)
      const updated = await apiSend<MeProfile>("PATCH", "/v1/me", { weather_values: { [place]: values } }, headers)
      queryClient.setQueryData(["me"], updated)
      return true
    } catch {
      await queryClient.invalidateQueries({ queryKey: ["me"] })
      return false
    } finally {
      setSaving(false)
    }
  }
  return { save, saving }
}
