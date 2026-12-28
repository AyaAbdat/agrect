import { useTranslation } from "react-i18next"
import { UNIT_KG_HA } from "../../../lib/units"
import { formatMediumDate } from "../../weather/format"
import { showDecimal } from "../display"
import { decimalInput } from "../errors"
import { activeLang, type BlockDetail } from "../types"
import { FactRow } from "../wizard/wizardUi"

/** Decimals the person typed, so 0.125 m is not shown as 0.13 m. */
function typedPlaces(value: string | null | undefined): number {
  return decimalInput(value ?? null).split(".")[1]?.length ?? 0
}

/** Read-only planting rows of the block's crop group (block setup and wizard review). */
export function PlantingFacts({ block }: { block: BlockDetail }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const missing = t("common.missing")
  const g = (key: string) => t(`blocks.group.${key}`)
  const planting = block.plantings[0]
  const group = block.crop?.group ?? "tree_vine"
  const number = (value: string | number | null | undefined, places: number, unit: string) => {
    const shown = showDecimal(value, places, lang, missing)
    return shown === missing ? missing : `${shown} ${unit}`
  }
  const date = (value: string | null | undefined) =>
    value == null ? missing : formatMediumDate(value, lang)
  const year = planting?.planting_year == null ? missing : String(planting.planting_year)
  const rate = (
    <FactRow label={g("seedingRate")} value={number(planting?.seeding_rate_kg_ha, typedPlaces(planting?.seeding_rate_kg_ha), UNIT_KG_HA)} />
  )
  const plants = (
    <FactRow label={g("plantsPerHa")} value={number(planting?.plants_per_ha, 0, g("unitPlantsHa"))} />
  )

  if (group === "tree_vine") {
    return planting?.planting_date_mode === "exact" && planting.planting_date !== null ? (
      <FactRow label={g("plantingDate")} value={date(planting.planting_date)} />
    ) : (
      <FactRow label={t("blocks.plantingYear")} value={year} />
    )
  }
  if (group === "vegetable") {
    const transplanted = planting?.establishment === "transplanting"
    const setting = planting?.vegetable_setting
    return (
      <>
        <FactRow
          label={g("setting")}
          value={setting == null ? missing : g(setting === "greenhouse" ? "greenhouse" : "openField")}
        />
        <FactRow
          label={g("establishment")}
          value={
            planting?.establishment == null ? missing : g(transplanted ? "transplanting" : "directSeeding")
          }
        />
        {transplanted ? (
          <FactRow label={g("transplantDate")} value={date(planting.transplant_date)} />
        ) : (
          <FactRow label={g("sowingDate")} value={date(planting?.sowing_date)} />
        )}
        <FactRow label={t("pivots.sowing.year")} value={year} />
        {!transplanted ? rate : null}
        {transplanted && planting.plants_per_ha !== null ? plants : null}
        {transplanted && planting.plants_per_ha === null ? (
          <>
            <FactRow
              label={t("blocks.spacing")}
              value={
                planting.row_spacing_m === null || planting.plant_spacing_m === null
                  ? missing
                  : t("blocks.spacingPair", {
                      row: showDecimal(planting.row_spacing_m, typedPlaces(planting.row_spacing_m), lang, missing),
                      tree: showDecimal(planting.plant_spacing_m, typedPlaces(planting.plant_spacing_m), lang, missing),
                      unit: t("blocks.unitM"),
                    })
              }
            />
            <FactRow
              label={g("plantDensity")}
              value={number(planting.plant_density_plants_ha, 0, g("unitPlantsHa"))}
              tag="calculated"
            />
          </>
        ) : null}
      </>
    )
  }
  const perennial = planting?.forage_cycle === "perennial"
  return (
    <>
      {group === "forage" ? (
        <FactRow
          label={g("cycle")}
          value={planting?.forage_cycle == null ? missing : g(planting.forage_cycle)}
        />
      ) : null}
      <FactRow label={g("sowingDate")} value={date(planting?.sowing_date)} />
      {perennial ? (
        <FactRow
          label={g("establishmentYear")}
          value={planting.establishment_year === null ? missing : String(planting.establishment_year)}
        />
      ) : (
        <FactRow label={t("pivots.sowing.year")} value={year} />
      )}
      {group === "industrial" && planting?.plants_per_ha != null ? plants : rate}
    </>
  )
}
