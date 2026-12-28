import type { ReactNode } from "react"
import { useAuth } from "../app/auth"
import { canAdd, type Action, type Part } from "../lib/access"

/** Renders its children only when the signed-in person may add records in this part (D-123). */
export function IfCanAdd({ part, action, children }: { part: Part | null; action?: Action; children: ReactNode }) {
  const { access } = useAuth()
  return canAdd(access, part, action) ? <>{children}</> : null
}
