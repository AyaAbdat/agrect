import { useQuery } from "@tanstack/react-query"
import { apiGet } from "../lib/api"
import { initials, useAuthImage } from "../lib/useAuthImage"

export type FarmHead = { id: string; name: string; has_logo: boolean; version: number }

export function useFarmHead(farmId: string | null) {
  return useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmHead>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
}

/** The farm's logo, or its initials when there is none (or it cannot be loaded). */
export function FarmLogo({ farm, large = false }: { farm: FarmHead | undefined; large?: boolean }) {
  const logo = useAuthImage(
    farm?.has_logo === true ? `/v1/farms/${farm.id}/logo` : null,
    farm?.version ?? 0,
  )
  const size = large ? "size-24 rounded-2xl" : "size-[30px] rounded-lg"
  if (logo !== null) {
    return <img src={logo} alt="" className={`${size} shrink-0 bg-white object-contain`} />
  }
  return (
    <span
      className={`${size} flex shrink-0 items-center justify-center bg-mint font-bold text-pri ${
        large ? "text-[32px]" : "text-[12px]"
      }`}
      aria-hidden="true"
    >
      {initials(farm?.name)}
    </span>
  )
}
