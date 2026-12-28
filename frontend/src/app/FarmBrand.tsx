import { useTranslation } from "react-i18next"
import { useAuth } from "./auth"
import { FarmLogo, useFarmHead } from "./FarmLogo"

/** Farm logo (or initials), farm name and "Powered by Agrect" (12 Dec design, section 12). */
export function FarmBrand() {
  const { t } = useTranslation()
  const { currentFarmId } = useAuth()
  const farm = useFarmHead(currentFarmId).data
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <FarmLogo farm={farm} />
      <div className="min-w-0 leading-tight">
        <div className="truncate text-[15px] font-bold">{farm?.name ?? t("app.name")}</div>
        <div className="text-[12px] text-mut">{t("app.poweredBy")}</div>
      </div>
    </div>
  )
}
