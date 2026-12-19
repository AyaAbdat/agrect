import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import { apiGet } from "../lib/api"
import { initials, useAuthImage } from "../lib/useAuthImage"
import { useAuth } from "./auth"

type FarmHead = { id: string; name: string; has_logo: boolean; version: number }

/** Farm logo (or initials), farm name and "Powered by Agrect" (12 Dec design, section 12). */
export function FarmBrand() {
  const { t } = useTranslation()
  const { currentFarmId } = useAuth()
  const farmQuery = useQuery({
    queryKey: ["farm", currentFarmId],
    queryFn: () => apiGet<FarmHead>(`/v1/farms/${currentFarmId}`),
    enabled: currentFarmId !== null,
  })
  const farm = farmQuery.data
  const logo = useAuthImage(
    farm?.has_logo === true ? `/v1/farms/${farm.id}/logo` : null,
    farm?.version ?? 0,
  )
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      {logo !== null ? (
        <img src={logo} alt="" className="size-[30px] shrink-0 rounded-lg object-contain" />
      ) : (
        <span
          className="flex size-[30px] shrink-0 items-center justify-center rounded-lg bg-mint text-[12px] font-bold text-pri"
          aria-hidden="true"
        >
          {initials(farm?.name)}
        </span>
      )}
      <div className="min-w-0 leading-tight">
        <div className="truncate text-[15px] font-bold">{farm?.name ?? t("app.name")}</div>
        <div className="text-[12px] text-mut">{t("app.poweredBy")}</div>
      </div>
    </div>
  )
}
