import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate, useParams } from "react-router"
import { Button } from "@/components/ui/button"
import { useAuth } from "../app/auth"
import { LangSwitcher } from "../components/LangSwitcher"
import { LogoMark } from "../components/LogoMark"
import { ApiError, apiGet, apiSend, apiUpload } from "../lib/api"
import { PhotoPicker } from "./PhotoPicker"

const fieldClass =
  "h-11 w-full rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[16px] outline-none focus:ring-2 focus:ring-mint sm:text-[13px]"

type InvitePublic = {
  farm_id: string
  farm_name: string
  first_name: string | null
  last_name: string | null
  email: string
  job: string
  parts: string[]
  can_add: boolean
  expires_at: string
  account_exists: boolean
}

export function PublicCard({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-dvh items-start justify-center bg-bg p-4 pt-[max(1rem,env(safe-area-inset-top))] sm:items-center sm:p-6">
      <div className="flex w-full max-w-[460px] flex-col gap-4 rounded-[20px] border border-line bg-white p-6 sm:p-9">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <LogoMark size={36} />
            <span className="text-[20px] font-bold">{t("app.name")}</span>
          </div>
          <LangSwitcher />
        </div>
        {children}
      </div>
    </div>
  )
}

/** Accept an invite and sign up (D-TI-04): name pre-filled, password, optional photo. */
export function InvitePage() {
  const { t } = useTranslation()
  const { token = "" } = useParams()
  const navigate = useNavigate()
  const { signInWithToken, chooseFarm } = useAuth()
  const inviteQuery = useQuery({
    queryKey: ["invite", token],
    queryFn: () => apiGet<InvitePublic>(`/v1/invites/${token}`),
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
  const [first, setFirst] = useState<string | null>(null)
  const [last, setLast] = useState<string | null>(null)
  const [password, setPassword] = useState("")
  const [photo, setPhoto] = useState<Blob | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  if (inviteQuery.isLoading) {
    return (
      <PublicCard>
        <p className="text-mut">{t("common.loading")}</p>
      </PublicCard>
    )
  }
  if (inviteQuery.isError || inviteQuery.data === undefined) {
    const code = inviteQuery.error instanceof ApiError ? inviteQuery.error.code : ""
    return (
      <PublicCard>
        <h1 className="text-[20px] font-bold">{t("invite.unavailableTitle")}</h1>
        <p className="text-mut">
          {t(code === "invite.expired" ? "invite.expired" : code === "invite.used" ? "invite.used" : "invite.notFound")}
        </p>
      </PublicCard>
    )
  }
  const invite = inviteQuery.data
  const firstName = first ?? invite.first_name ?? ""
  const lastName = last ?? invite.last_name ?? ""

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    if (firstName.trim() === "") {
      setError("invite.firstRequired")
      return
    }
    if (!invite.account_exists && password.length < 8) {
      setError("invite.passwordShort")
      return
    }
    setSaving(true)
    try {
      const result = await apiSend<{ access_token: string }>("POST", `/v1/invites/${token}/accept`, {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        password,
      })
      await signInWithToken(result.access_token)
      if (photo !== null) {
        const form = new FormData()
        form.append("file", photo, "photo.jpg")
        try {
          await apiUpload("/v1/me/photo", form, undefined, { method: "PUT" })
        } catch {
          // The account works without the photo; it can be added later from the profile.
        }
      }
      chooseFarm(invite.farm_id)
      void navigate("/today", { replace: true })
    } catch (caught) {
      setSaving(false)
      if (caught instanceof ApiError && caught.code === "auth.invalid_credentials") setError("invite.wrongPassword")
      else if (caught instanceof ApiError && caught.code === "invite.expired") setError("invite.expired")
      else setError("invite.failed")
    }
  }

  return (
    <PublicCard>
      <div>
        <h1 className="text-[22px] font-bold leading-tight">{t("invite.title", { farm: invite.farm_name })}</h1>
        <p className="mt-1 text-mut">{t("invite.sub", { job: t(`team.roles.${invite.job}`) })}</p>
      </div>
      <form className="flex flex-col gap-4" noValidate onSubmit={(event) => void submit(event)}>
        <PhotoPicker name={`${firstName} ${lastName}`} onChange={setPhoto} />
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1.5 text-[12px] font-medium">
            {t("access.firstName")}
            <input className={fieldClass} value={firstName} onChange={(e) => setFirst(e.target.value)} autoComplete="given-name" />
          </label>
          <label className="flex flex-col gap-1.5 text-[12px] font-medium">
            {t("access.lastName")}
            <input className={fieldClass} value={lastName} onChange={(e) => setLast(e.target.value)} autoComplete="family-name" />
          </label>
        </div>
        <label className="flex flex-col gap-1.5 text-[12px] font-medium">
          {t("login.email")}
          <input className={`${fieldClass} bg-[#F9FAFB] text-mut`} value={invite.email} readOnly dir="ltr" />
        </label>
        <label className="flex flex-col gap-1.5 text-[12px] font-medium">
          {t(invite.account_exists ? "invite.existingPassword" : "invite.newPassword")}
          <input
            className={fieldClass}
            type="password"
            autoComplete={invite.account_exists ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {!invite.account_exists ? <span className="font-normal text-mut">{t("invite.passwordHint")}</span> : null}
        </label>
        {error !== null ? (
          <p className="text-[12px] text-red" role="alert">
            {t(error)}
          </p>
        ) : null}
        <Button type="submit" disabled={saving} className="h-[46px] w-full rounded-[10px] text-[14px] font-semibold">
          {t(saving ? "invite.joining" : "invite.join")}
        </Button>
      </form>
    </PublicCard>
  )
}

export function ResetPasswordPage() {
  const { t } = useTranslation()
  const { token = "" } = useParams()
  const navigate = useNavigate()
  const { signInWithToken } = useAuth()
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (password.length < 8) {
      setError("invite.passwordShort")
      return
    }
    setSaving(true)
    try {
      const result = await apiSend<{ access_token: string }>("POST", `/v1/auth/password-reset/${token}`, { password })
      await signInWithToken(result.access_token)
      void navigate("/today", { replace: true })
    } catch (caught) {
      setSaving(false)
      setError(caught instanceof ApiError && caught.code === "reset.expired" ? "reset.expired" : "reset.notFound")
    }
  }
  return (
    <PublicCard>
      <h1 className="text-[22px] font-bold">{t("reset.title")}</h1>
      <form className="flex flex-col gap-4" noValidate onSubmit={(event) => void submit(event)}>
        <label className="flex flex-col gap-1.5 text-[12px] font-medium">
          {t("invite.newPassword")}
          <input className={fieldClass} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <span className="font-normal text-mut">{t("invite.passwordHint")}</span>
        </label>
        {error !== null ? (
          <p className="text-[12px] text-red" role="alert">
            {t(error)}
          </p>
        ) : null}
        <Button type="submit" disabled={saving} className="h-[46px] w-full rounded-[10px] text-[14px] font-semibold">
          {t("reset.submit")}
        </Button>
      </form>
    </PublicCard>
  )
}
