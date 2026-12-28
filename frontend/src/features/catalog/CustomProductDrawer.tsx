import { useQueryClient } from "@tanstack/react-query"
import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import { journalErrorState } from "../journal/errors"
import type { Product } from "../journal/types"
import { FieldError, FieldLabel, fieldClass } from "../weather/ui"

/** The farm's own product: only a name; the label can be filled in now or later. */
export function CustomProductDrawer({
  farmId,
  onClose,
  onSaved,
}: {
  farmId: string
  onClose: () => void
  /** `label` is true when the person asked for the full label form next. */
  onSaved: (product: Product, label: boolean) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [name, setName] = useState("")
  const [error, setError] = useState<string | undefined>(undefined)
  const [saving, setSaving] = useState(false)

  async function save(label: boolean) {
    if (name.trim() === "") {
      setError("journal.errors.productNameRequired")
      return
    }
    setError(undefined)
    setSaving(true)
    try {
      const saved = await apiSend<Product>("POST", `/v1/farms/${farmId}/products`, { name: name.trim() })
      void queryClient.invalidateQueries({ queryKey: ["products", farmId] })
      void queryClient.invalidateQueries({ queryKey: ["stock", farmId] })
      onSaved(saved, label)
    } catch (caught) {
      setSaving(false)
      const parsed = journalErrorState(caught)
      setError(parsed.fields.name ?? parsed.form ?? "journal.errors.save")
    }
  }

  return (
    <Drawer
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      crumb={t("catalog.filters.mine")}
      title={t("catalog.own.title")}
      sub={t("catalog.own.sub")}
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          void save(false)
        }}
      >
        <label className="block">
          <FieldLabel label={t("journal.productName")} tag="required" />
          <input
            className={`${fieldClass} min-h-11 text-[16px] sm:text-[13px]`}
            dir="auto"
            value={name}
            aria-invalid={error !== undefined}
            onChange={(change) => setName(change.target.value)}
          />
          <FieldError message={error} />
        </label>
        <button
          type="submit"
          className="min-h-12 rounded-full bg-pri px-4 text-[14px] font-semibold text-white disabled:opacity-60"
          disabled={saving}
        >
          {t("journal.save")}
        </button>
        <button
          type="button"
          className="min-h-11 text-[13px] font-semibold text-pri underline"
          disabled={saving}
          onClick={() => void save(true)}
        >
          {t("catalog.own.label")}
        </button>
      </form>
    </Drawer>
  )
}
