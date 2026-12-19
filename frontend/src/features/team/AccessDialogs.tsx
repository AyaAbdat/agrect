import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { Mail } from "lucide-react"
import { Modal } from "../../components/Modal"
import { ApiError, apiSend } from "../../lib/api"
import type { Action, Money, Part } from "../../lib/access"
import { FieldError, FieldLabel, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"
import { AccessForm, accessErrors, emptyAccess, type AccessValues } from "./AccessForm"
import type { InviteResult, Worker } from "./types"

type Blocks = { id: string; name: string }[]

function apiFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  const map: Record<string, string> = {}
  for (const [field, code] of Object.entries(error.fields)) map[field] = `access.errors.${code.replace(/\./g, "_")}`
  return map
}

function formErrorKey(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "validation_error") return "access.errors.fix"
    if (error.code === "conflict.version") return "access.errors.conflict"
    if (error.code === "access.denied") return "access.errors.denied"
  }
  return "access.errors.save"
}

export function InviteDialog({
  open,
  onClose,
  farmId,
  farmName,
  blocks,
  onInvited,
}: {
  open: boolean
  onClose: () => void
  farmId: string
  farmName: string
  blocks: Blocks
  onInvited: (result: InviteResult) => void
}) {
  const { t, i18n } = useTranslation()
  const [first, setFirst] = useState("")
  const [last, setLast] = useState("")
  const [email, setEmail] = useState("")
  const [values, setValues] = useState<AccessValues>(emptyAccess)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setFirst("")
    setLast("")
    setEmail("")
    setValues(emptyAccess())
    setErrors({})
    setFormError(null)
  }, [open])

  async function submit() {
    const found = accessErrors(values)
    if (first.trim() === "") found.first_name = "access.errors.firstRequired"
    if (last.trim() === "") found.last_name = "access.errors.lastRequired"
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) found.email = "access.errors.emailInvalid"
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    try {
      const result = await apiSend<InviteResult>("POST", `/v1/farms/${farmId}/invites`, {
        first_name: first.trim(),
        last_name: last.trim(),
        email: email.trim(),
        language: i18n.resolvedLanguage,
        ...values,
      })
      onInvited(result)
      onClose()
    } catch (error) {
      setErrors(apiFieldErrors(error))
      setFormError(formErrorKey(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy="invite-title"
      title={t("access.inviteTitle")}
      sub={t("access.inviteSub", { farm: farmName })}
      footer={
        <>
          {formError !== null ? <p className="me-auto self-center text-[12px] text-red">{t(formError)}</p> : null}
          <button type="button" className={outlineBtn} onClick={onClose} disabled={saving}>
            {t("journal.cancel")}
          </button>
          <button type="button" className={`${primaryBtn} disabled:opacity-60`} onClick={() => void submit()} disabled={saving}>
            {t("access.sendInvite")}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label>
            <FieldLabel label={t("access.firstName")} tag="required" />
            <input className={fieldClass} value={first} onChange={(e) => setFirst(e.target.value)} autoComplete="off" />
            <FieldError message={errors.first_name} />
          </label>
          <label>
            <FieldLabel label={t("access.lastName")} tag="required" />
            <input className={fieldClass} value={last} onChange={(e) => setLast(e.target.value)} autoComplete="off" />
            <FieldError message={errors.last_name} />
          </label>
        </div>
        <label>
          <FieldLabel label={t("access.email")} tag="required" />
          <span className="relative block">
            <input
              className={`${fieldClass} pe-9`}
              type="email"
              inputMode="email"
              dir="ltr"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="off"
            />
            <Mail className="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-mut" aria-hidden="true" />
          </span>
          <FieldError message={errors.email} />
        </label>
        <AccessForm values={values} onChange={setValues} blocks={blocks} errors={errors} />
      </div>
    </Modal>
  )
}

export function EditAccessDialog({
  person,
  onClose,
  farmId,
  blocks,
  onSaved,
}: {
  person: Worker | null
  onClose: () => void
  farmId: string
  blocks: Blocks
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const [values, setValues] = useState<AccessValues>(emptyAccess)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)

  useEffect(() => {
    if (person === null) return
    setValues({
      job: person.role,
      parts: (person.access?.parts ?? []) as Part[],
      all_blocks: person.access?.all_blocks ?? true,
      block_ids: person.access?.block_ids ?? [],
      can_add: person.access?.can_add ?? false,
      actions: (person.access?.actions ?? []) as Action[],
      money: (person.access?.money ?? []) as Money[],
    })
    setErrors({})
    setFormError(null)
    setConfirmRemove(false)
  }, [person])

  if (person === null) return null
  const headers = { "If-Match": String(person.version) }

  async function save() {
    if (person === null) return
    const found = accessErrors(values)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    try {
      await apiSend("PUT", `/v1/farms/${farmId}/people/${person.id}/access`, values, headers)
      onSaved()
      onClose()
    } catch (error) {
      setErrors(apiFieldErrors(error))
      setFormError(formErrorKey(error))
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (person === null) return
    setSaving(true)
    try {
      await apiSend("DELETE", `/v1/farms/${farmId}/people/${person.id}/access`, undefined, headers)
      onSaved()
      onClose()
    } catch (error) {
      setFormError(formErrorKey(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      labelledBy="edit-access-title"
      title={t("access.editTitle")}
      sub={`${person.name}${person.email ? ` · ${person.email}` : ""}`}
      footer={
        <>
          {confirmRemove ? (
            <>
              <p className="me-auto self-center text-[12px] text-red">{t("access.removeConfirm", { name: person.name })}</p>
              <button type="button" className={outlineBtn} onClick={() => setConfirmRemove(false)} disabled={saving}>
                {t("journal.cancel")}
              </button>
              <button
                type="button"
                className="h-9 rounded-full bg-red px-4 text-[13px] font-semibold text-white disabled:opacity-60"
                onClick={() => void remove()}
                disabled={saving}
              >
                {t("access.remove")}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="me-auto h-9 rounded-full px-2 text-[13px] font-semibold text-red"
                onClick={() => setConfirmRemove(true)}
              >
                {t("access.remove")}
              </button>
              {formError !== null ? <p className="self-center text-[12px] text-red">{t(formError)}</p> : null}
              <button type="button" className={outlineBtn} onClick={onClose} disabled={saving}>
                {t("journal.cancel")}
              </button>
              <button type="button" className={`${primaryBtn} disabled:opacity-60`} onClick={() => void save()} disabled={saving}>
                {t("access.saveChanges")}
              </button>
            </>
          )}
        </>
      }
    >
      <AccessForm values={values} onChange={setValues} blocks={blocks} errors={errors} />
    </Modal>
  )
}
