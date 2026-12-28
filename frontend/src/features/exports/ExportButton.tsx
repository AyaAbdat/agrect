import { Download } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useAuth } from "../../app/auth"
import { canSee } from "../../lib/access"
import { ExportDialog } from "./ExportDialog"
import { TEMPLATES, type ExportTemplate } from "./types"

/** "Export" on a list or report: opens the picker on this list's template. */
export function ExportButton({
  template,
  label,
  blockId,
  personId,
  from,
  to,
}: {
  template: ExportTemplate
  label?: string
  /** Starts with this block or person chosen. */
  blockId?: string
  personId?: string
  from?: string
  to?: string
}) {
  const { t } = useTranslation()
  const { access, currentFarmId } = useAuth()
  const [open, setOpen] = useState(false)
  const part = TEMPLATES.find((row) => row.id === template)?.part ?? null
  // The support view of the admin console is read only: it makes no files.
  if (currentFarmId === null || access.read_only || !canSee(access, part)) return null
  return (
    <>
      <button
        type="button"
        className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-white px-4 text-[13px] font-semibold"
        onClick={() => setOpen(true)}
      >
        <Download className="size-4" aria-hidden="true" />
        {label ?? t("exports.button")}
      </button>
      {open ? (
        <ExportDialog
          farmId={currentFarmId}
          template={template}
          blockId={blockId}
          personId={personId}
          from={from}
          to={to}
          onClose={() => setOpen(false)}
        />
      ) : null}
    </>
  )
}
