export type LightUnit = "j_cm2" | "mol_m2_par"
export type HumidityDeficitUnit = "g_m3" | "g_kg"

export type UserUnits = {
  light: LightUnit
  humidity_deficit: HumidityDeficitUnit
}

export type FarmSummary = {
  id: string
  name: string
  access?: "owner" | "member"
  suspended?: boolean
  has_logo?: boolean
}

export type MeProfile = {
  id: string
  email: string
  name?: string | null
  phone?: string | null
  language?: string | null
  role?: "owner" | "staff" | "admin" | null
  has_photo?: boolean
  units?: UserUnits | null
  /** D-141: weather values picked for the Today card and the top bar. */
  weather_values?: { today: string[]; strip: string[] } | null
  version?: number
  farms: FarmSummary[]
}
