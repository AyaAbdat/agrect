import { useTranslation } from "react-i18next"
import { UNIT_KG_HA, UNIT_M } from "../../../lib/units"
import { cn } from "../../../lib/utils"
import { Field, inputClass } from "../../pivots/ui"
import { activeLang, type CropGroup } from "../types"
import { decimalWire } from "../wizard/numbers"
import { useCalcPreview } from "../wizard/useCalcPreview"
import { CalculatedField, showServerNumber } from "../wizard/wizardUi"
import { isPerennialForage, yearDate, type GroupValues } from "./groupValues"

type Props = {
  group: CropGroup
  values: GroupValues
  errors: Record<string, string>
  onChange: (changes: Partial<GroupValues>) => void
  yearRequired?: boolean
}

function Choice<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: ReadonlyArray<{ id: T; label: string }>
  value: T | ""
  onChange: (value: T) => void
}) {
  return (
    <fieldset className="min-w-0 sm:col-span-2">
      <legend className="mb-1.5 text-[13px] font-semibold">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => (
          <button
            key={option.id}
            type="button"
            aria-pressed={value === option.id}
            onClick={() => onChange(option.id)}
            className={cn(
              "inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold",
              value === option.id ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </fieldset>
  )
}

type InputName = Exclude<
  keyof GroupValues,
  "planting_date_mode" | "forage_cycle" | "vegetable_setting" | "establishment" | "amount"
>

function Input({
  name,
  label,
  kind,
  unit,
  required = false,
  values,
  errors,
  onChange,
}: Pick<Props, "values" | "errors" | "onChange"> & {
  name: InputName
  label: string
  kind: "date" | "decimal" | "numeric"
  unit?: string
  required?: boolean
}) {
  return (
    <Field label={label} unit={unit} tag={required ? "required" : "optional"} error={errors[name]}>
      <input
        className={inputClass}
        type={kind === "date" ? "date" : "text"}
        inputMode={kind === "date" ? undefined : kind}
        autoComplete="off"
        value={values[name]}
        onChange={(event) => onChange({ [name]: event.target.value })}
      />
    </Field>
  )
}

function PlantDensity({ values }: { values: GroupValues }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const preview = useCalcPreview<{ plant_density_plants_ha: string | null }>("/v1/calc/registry/planting", {
    mode: "plants",
    row_spacing_m: decimalWire(values.row_spacing_m),
    plant_spacing_m: decimalWire(values.plant_spacing_m),
  })
  return (
    <CalculatedField
      label={t("blocks.group.plantDensity")}
      value={showServerNumber(preview.data?.plant_density_plants_ha ?? null, 0, lang)}
      unit={t("blocks.group.unitPlantsHa")}
      help={t("blocks.group.plantDensityHelp")}
      error={preview.error ?? undefined}
    />
  )
}

/** The planting fields of one crop group, and nothing else (D-134). */
export function GroupPlantingFields({ group, values, errors, onChange, yearRequired = false }: Props) {
  const { t } = useTranslation()
  const g = (key: string) => t(`blocks.group.${key}`)
  const shared = { values, errors, onChange }
  const perennial = isPerennialForage(group, values)
  const dated = yearDate(group, values) !== ""
  const year = perennial ? (
    <Input
      {...shared}
      name="establishment_year"
      label={g("establishmentYear")}
      kind="numeric"
      required={yearRequired && !dated}
    />
  ) : dated ? null : (
    <Input
      {...shared}
      name="planting_year"
      label={t(group === "tree_vine" ? "blocks.plantingYear" : "pivots.sowing.year")}
      kind="numeric"
      required={yearRequired}
    />
  )
  const sowingDate = <Input {...shared} name="sowing_date" label={g("sowingDate")} kind="date" />
  const seedingRate = (
    <Input {...shared} name="seeding_rate_kg_ha" label={g("seedingRate")} kind="decimal" unit={UNIT_KG_HA} />
  )
  const plantsPerHa = (
    <Input
      {...shared}
      name="plants_per_ha"
      label={g("plantsPerHa")}
      kind="numeric"
      unit={g("unitPlantsHa")}
    />
  )

  let fields
  if (group === "tree_vine") {
    fields = (
      <>
        <Choice
          label={g("plantingDate")}
          options={[
            { id: "season", label: g("bySeason") },
            { id: "exact", label: g("exactDate") },
          ]}
          value={values.planting_date_mode}
          onChange={(planting_date_mode) => onChange({ planting_date_mode })}
        />
        {values.planting_date_mode === "exact" ? (
          <Input {...shared} name="planting_date" label={g("plantingDate")} kind="date" />
        ) : null}
        {year}
      </>
    )
  } else if (group === "vegetable") {
    fields = (
      <>
        <Choice
          label={g("setting")}
          options={[
            { id: "open_field", label: g("openField") },
            { id: "greenhouse", label: g("greenhouse") },
          ]}
          value={values.vegetable_setting}
          onChange={(vegetable_setting) => onChange({ vegetable_setting })}
        />
        <Choice
          label={g("establishment")}
          options={[
            { id: "direct_seeding", label: g("directSeeding") },
            { id: "transplanting", label: g("transplanting") },
          ]}
          value={values.establishment}
          onChange={(establishment) => onChange({ establishment })}
        />
        {values.establishment === "direct_seeding" ? sowingDate : null}
        {values.establishment === "transplanting" ? (
          <Input {...shared} name="transplant_date" label={g("transplantDate")} kind="date" />
        ) : null}
        {year}
        {values.establishment === "direct_seeding" ? seedingRate : null}
        {values.establishment === "transplanting" ? (
          <>
            <Choice
              label={g("density")}
              options={[
                { id: "spacing", label: g("bySpacing") },
                { id: "plants", label: g("byPlants") },
              ]}
              value={values.amount}
              onChange={(amount) => onChange({ amount })}
            />
            {values.amount === "plants" ? (
              plantsPerHa
            ) : (
              <>
                <Input {...shared} name="row_spacing_m" label={t("blocks.rowSpacing")} kind="decimal" unit={UNIT_M} />
                <Input {...shared} name="plant_spacing_m" label={g("plantSpacing")} kind="decimal" unit={UNIT_M} />
                <PlantDensity values={values} />
              </>
            )}
          </>
        ) : null}
      </>
    )
  } else {
    fields = (
      <>
        {group === "forage" ? (
          <Choice
            label={g("cycle")}
            options={[
              { id: "annual", label: g("annual") },
              { id: "perennial", label: g("perennial") },
            ]}
            value={values.forage_cycle}
            onChange={(forage_cycle) => onChange({ forage_cycle })}
          />
        ) : null}
        {sowingDate}
        {year}
        {group === "industrial" ? (
          <Choice
            label={g("sownAs")}
            options={[
              { id: "rate", label: g("byKg") },
              { id: "plants", label: g("byPlants") },
            ]}
            value={values.amount === "plants" ? "plants" : "rate"}
            onChange={(amount) => onChange({ amount })}
          />
        ) : null}
        {group === "industrial" && values.amount === "plants" ? plantsPerHa : seedingRate}
      </>
    )
  }
  return (
    <div>
      <div className="grid gap-4 sm:grid-cols-2">{fields}</div>
      {dated ? <p className="mt-2 text-[12px] text-mut">{g("yearFromDate")}</p> : null}
    </div>
  )
}
