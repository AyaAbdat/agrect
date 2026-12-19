import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { NavLink } from "react-router"
import { Button } from "@/components/ui/button"
import { settingsNav, settingsPath } from "../../app/navigation"
import { isLang, type Lang } from "../../i18n"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { crumbClass, navItemClass, sectionLabelClass } from "../../lib/navStyles"
import {
  ChoiceChip,
  FieldError,
  LoadError,
  PageSkeleton,
  fieldClass,
  primaryBtn,
} from "../weather/ui"
import type { MeProfile } from "./types"

const PROFILE_LANGS: { code: Lang; labelKey: string }[] = [
  { code: "en", labelKey: "menu.en" },
  { code: "fr", labelKey: "menu.fr" },
  { code: "ar", labelKey: "menu.ar" },
]

type FieldErrors = {
  name?: string
  phone?: string
  language?: string
}

function profileErrorKey(code: string): string {
  switch (code) {
    case "user.name_too_long":
    case "me.name_invalid":
      return "profile.errors.name"
    case "user.phone_invalid":
    case "me.phone_invalid":
      return "profile.errors.phone"
    case "user.language_invalid":
    case "me.language_invalid":
      return "profile.errors.language"
    case "conflict.version":
    case "conflict.version_required":
      return "profile.errors.conflict"
    default:
      return "profile.errors.save"
  }
}

export function ProfilePage() {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => apiGet<MeProfile>("/v1/me"),
  })

  const [name, setName] = useState("")
  const [phone, setPhone] = useState("")
  const [language, setLanguage] = useState<Lang>(() => {
    const current = i18n.resolvedLanguage ?? i18n.language
    return isLang(current) ? current : "fr"
  })
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [savedNotice, setSavedNotice] = useState(false)
  const [saving, setSaving] = useState(false)
  const [switchingLang, setSwitchingLang] = useState(false)
  const lastSyncedRef = useRef<{ id: string; name: string; phone: string } | null>(null)

  useEffect(() => {
    const me = meQuery.data
    if (me === undefined) return
    const savedName = me.name ?? ""
    const savedPhone = me.phone ?? ""
    const prev = lastSyncedRef.current
    if (prev === null || prev.id !== me.id) {
      setName(savedName)
      setPhone(savedPhone)
      setFieldErrors({})
    } else {
      if (prev.name !== savedName) setName(savedName)
      if (prev.phone !== savedPhone) setPhone(savedPhone)
    }
    lastSyncedRef.current = { id: me.id, name: savedName, phone: savedPhone }
    if (isLang(me.language)) {
      setLanguage(me.language)
    }
  }, [meQuery.data])

  async function patchMe(payload: Record<string, unknown>, version: number | undefined) {
    const headers: Record<string, string> = {}
    if (version !== undefined) headers["If-Match"] = String(version)
    return apiSend<MeProfile>("PATCH", "/v1/me", payload, headers)
  }

  async function handleLanguageSelect(nextLang: Lang) {
    const me = meQuery.data
    if (me === undefined || nextLang === language || saving || switchingLang) return
    const previousLang = language
    setLanguage(nextLang)
    setFormError(null)
    setSavedNotice(false)
    setSwitchingLang(true)
    try {
      const updated = await patchMe({ language: nextLang }, me.version)
      queryClient.setQueryData(["me"], updated)
      await i18n.changeLanguage(nextLang)
    } catch (error: unknown) {
      setLanguage(previousLang)
      if (
        error instanceof ApiError &&
        (error.status === 409 || error.status === 412 || error.status === 428)
      ) {
        setFormError("profile.errors.conflict")
        void meQuery.refetch()
      } else {
        setFormError("profile.errors.save")
      }
    } finally {
      setSwitchingLang(false)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const me = meQuery.data
    if (me === undefined || saving) return
    setFormError(null)
    setFieldErrors({})
    setSavedNotice(false)
    setSaving(true)

    try {
      const updated = await patchMe(
        {
          name: name.trim() === "" ? null : name.trim(),
          phone: phone.trim() === "" ? null : phone.trim(),
          language,
        },
        me.version,
      )
      queryClient.setQueryData(["me"], updated)
      if (isLang(updated.language) && updated.language !== i18n.resolvedLanguage) {
        await i18n.changeLanguage(updated.language)
      }
      setSavedNotice(true)
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        if (error.status === 409 || error.status === 412 || error.status === 428) {
          setFormError("profile.errors.conflict")
          void meQuery.refetch()
        } else {
          const mapped: FieldErrors = {}
          if (error.fields.name !== undefined) mapped.name = profileErrorKey(error.fields.name)
          if (error.fields.phone !== undefined) mapped.phone = profileErrorKey(error.fields.phone)
          if (error.fields.language !== undefined) {
            mapped.language = profileErrorKey(error.fields.language)
          }
          if (Object.keys(mapped).length > 0) {
            setFieldErrors(mapped)
          } else {
            setFormError(profileErrorKey(error.code))
          }
        }
      } else {
        setFormError("profile.errors.save")
      }
    } finally {
      setSaving(false)
    }
  }

  const me = meQuery.data
  const roleDisplay = me?.role ? t(`settings.roles.${me.role}`, { defaultValue: me.role }) : t("common.missing")

  return (
    <div className="flex flex-col gap-5">
      <header>
        <p className={crumbClass}>{t("settings.crumb")}</p>
        <h1 className="text-[24px] font-bold leading-tight">{t("settings.title")}</h1>
        <p className="mt-1 text-mut">{t("settings.sub")}</p>
      </header>
      <div className="flex items-start gap-5">
        <nav className="w-[260px] shrink-0 rounded-2xl border border-line bg-white p-3">
          {settingsNav.map((group) => (
            <div key={group.labelKey}>
              <p className={sectionLabelClass}>{t(group.labelKey)}</p>
              {group.items.map((item) => (
                <NavLink
                  key={item.id}
                  to={settingsPath(item.id)}
                  end
                  className={({ isActive }) => navItemClass(isActive)}
                >
                  {t(item.labelKey)}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <section className="min-w-0 flex-1">
          {meQuery.isLoading ? <PageSkeleton /> : null}
          {meQuery.isError ? <LoadError onRetry={() => void meQuery.refetch()} /> : null}
          {meQuery.isSuccess && me !== undefined ? (
            <form
              className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-6"
              onSubmit={(event) => void handleSubmit(event)}
              noValidate
            >
              <div>
                <h2 className="text-[16px] font-bold">{t("profile.title")}</h2>
                <p className="mt-1 text-[13px] text-mut">{t("profile.sub")}</p>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <label className="block min-w-0">
                  <span className="mb-1.5 block text-[13px] font-semibold">
                    {t("profile.nameLabel")}
                  </span>
                  <input
                    type="text"
                    value={name}
                    placeholder={t("profile.namePlaceholder")}
                    onChange={(event) => {
                      setName(event.target.value)
                      setFieldErrors((prev) => ({ ...prev, name: undefined }))
                      setSavedNotice(false)
                    }}
                    aria-invalid={fieldErrors.name !== undefined}
                    className={fieldClass}
                  />
                  <FieldError message={fieldErrors.name} />
                </label>

                <label className="block min-w-0">
                  <span className="mb-1.5 flex items-center gap-2">
                    <span className="text-[13px] font-semibold">{t("profile.roleLabel")}</span>
                    <span className="rounded-full bg-[#F3F5F3] px-2 py-0.5 text-[10px] font-semibold text-mut">
                      {t("profile.roleTag")}
                    </span>
                  </span>
                  <input
                    type="text"
                    readOnly
                    value={roleDisplay}
                    className={`${fieldClass} cursor-not-allowed bg-[#F9FAFB] text-mut`}
                  />
                </label>

                <label className="block min-w-0">
                  <span className="mb-1.5 block text-[13px] font-semibold">
                    {t("profile.emailLabel")}
                  </span>
                  <input
                    type="email"
                    dir="ltr"
                    readOnly
                    value={me.email}
                    placeholder={t("profile.emailPlaceholder")}
                    className={`${fieldClass} cursor-not-allowed bg-[#F9FAFB] text-mut`}
                  />
                </label>

                <label className="block min-w-0">
                  <span className="mb-1.5 block text-[13px] font-semibold">
                    {t("profile.phoneLabel")}
                  </span>
                  <input
                    type="tel"
                    dir="ltr"
                    value={phone}
                    placeholder={t("profile.phonePlaceholder")}
                    onChange={(event) => {
                      setPhone(event.target.value)
                      setFieldErrors((prev) => ({ ...prev, phone: undefined }))
                      setSavedNotice(false)
                    }}
                    aria-invalid={fieldErrors.phone !== undefined}
                    className={fieldClass}
                  />
                  <FieldError message={fieldErrors.phone} />
                </label>
              </div>

              <div>
                <span className="mb-2 block text-[13px] font-semibold">
                  {t("profile.languageLabel")}
                </span>
                <div className="flex flex-wrap gap-2">
                  {PROFILE_LANGS.map((item) => (
                    <ChoiceChip
                      key={item.code}
                      selected={language === item.code}
                      onClick={() => void handleLanguageSelect(item.code)}
                    >
                      {t(item.labelKey)}
                    </ChoiceChip>
                  ))}
                </div>
                <p className="mt-2 text-[12px] text-mut">{t("profile.rtlHint")}</p>
                <FieldError message={fieldErrors.language} />
              </div>

              {savedNotice ? (
                <div
                  role="status"
                  className="rounded-xl bg-mint px-4 py-3 text-[13px] font-medium text-pri"
                >
                  {t("profile.saved")}
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-3">
                <FieldError message={formError ?? undefined} />
                <Button type="submit" className={primaryBtn} disabled={saving}>
                  {saving ? t("profile.saving") : t("profile.save")}
                </Button>
              </div>
            </form>
          ) : null}
        </section>
      </div>
    </div>
  )
}
