const RESOURCE_LABEL_KEYS: Record<string, string> = {
  "resource.labour_h": "costs.missingResource.labour_h",
  "resource.machine_h": "costs.missingResource.machine_h",
  "resource.fuel_l": "costs.missingResource.fuel_l",
  "resource.water_m3": "costs.missingResource.water_m3",
  "resource.energy_kwh": "costs.missingResource.energy_kwh",
  "Labour (h)": "costs.missingResource.labour_h",
  "Machine (h)": "costs.missingResource.machine_h",
  "Fuel (L)": "costs.missingResource.fuel_l",
  "Water (m³)": "costs.missingResource.water_m3",
  "Energy (kWh)": "costs.missingResource.energy_kwh",
}

/** The name of a missing price: a resource, or the product name as it is. */
export function resourceLabel(entry: string, t: (key: string) => string): string {
  const key = RESOURCE_LABEL_KEYS[entry]
  return key !== undefined ? t(key) : entry
}
