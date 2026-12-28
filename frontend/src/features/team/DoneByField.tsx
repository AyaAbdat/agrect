import { useQuery } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"
import type { TFunction } from "i18next"
import { useAuth } from "../../app/auth"
import { apiGet } from "../../lib/api"
import { inputClass } from "../pivots/ui"
import { FieldLabel } from "../weather/ui"
import type { DoneBy, WorkerList } from "./types"

/**
 * "Done by" (D-125): defaults to the signed-in person ("Me", value null); any person of the
 * farm can be picked, staff without the app included. Lists people only for those who may
 * see the team; others keep "Me".
 */
export function DoneByField({ value, onChange }: { value: string | null; onChange: (workerId: string | null) => void }) {
  const { t } = useTranslation()
  const { currentFarmId, access } = useAuth()
  const workersQuery = useQuery({
    queryKey: ["workers", currentFarmId],
    queryFn: () => apiGet<WorkerList>(`/v1/farms/${currentFarmId}/workers`),
    enabled: currentFarmId !== null && access.parts.includes("team_tasks"),
  })
  const people = (workersQuery.data?.workers ?? []).filter(
    (worker) => worker.active && worker.status !== "removed" && worker.id !== access.worker_id,
  )
  return (
    <label className="block">
      <FieldLabel label={t("access.doneBy")} />
      <select className={inputClass} value={value ?? ""} onChange={(event) => onChange(event.target.value === "" ? null : event.target.value)}>
        <option value="">{t("access.doneByMe")}</option>
        {people.map((worker) => (
          <option key={worker.id} value={worker.id}>
            {worker.name}
          </option>
        ))}
      </select>
    </label>
  )
}

/** "Ali · entered by Mohammed" when the person who did it is not the one who entered it. */
export function doneByText(doneBy: DoneBy | null | undefined, t: TFunction): string | null {
  if (doneBy === null || doneBy === undefined || doneBy.name === null) return null
  if (doneBy.differs && doneBy.entered_by_name !== null) {
    return t("access.enteredBy", { name: doneBy.name, by: doneBy.entered_by_name })
  }
  return doneBy.name
}
