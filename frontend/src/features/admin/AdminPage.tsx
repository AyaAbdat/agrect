import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import type { TFunction } from "i18next"
import { Navigate, useNavigate } from "react-router"
import { ChevronRight, LogOut, Search, Users } from "lucide-react"
import { useAuth } from "../../app/auth"
import { LangSwitcher } from "../../components/LangSwitcher"
import { LogoMark } from "../../components/LogoMark"
import { Modal } from "../../components/Modal"
import { ApiError, apiGet, apiSend, apiUpload } from "../../lib/api"
import { formatMediumDate as formatDate } from "../weather/format"
import { ChoiceChip, FieldError, FieldLabel, cardClass, fieldClass, outlineBtn, primaryBtn } from "../weather/ui"

type Client = {
  farm_id: string
  farm_name: string
  workspaces: "farm" | "greenhouse" | "both"
  status: "suspended" | "setup_not_finished" | "no_sign_in" | "active"
  last_sign_in_at: string | null
  owner: { id: string; email: string; name: string | null }
  blocks: number
  people: number
  logins: number
  suspended: boolean
  has_logo: boolean
  created_at: string
}

type Filter = "all" | "active" | "attention" | "suspended"

const STATUS_CLASS: Record<Client["status"], string> = {
  active: "bg-mint text-pri",
  setup_not_finished: "bg-[#FEF3C7] text-amb",
  no_sign_in: "bg-[#FEF3C7] text-amb",
  suspended: "bg-[#FEE2E2] text-red",
}

function relative(iso: string | null, lang: string, t: TFunction): string {
  if (iso === null) return t("admin.never")
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000)
  if (days <= 0) return t("admin.today")
  if (days === 1) return t("admin.yesterday")
  if (days < 30) return t("admin.daysAgo", { days })
  return formatDate(iso.slice(0, 10), lang)
}

function NewClientDialog({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (text: string) => void }) {
  const { t, i18n } = useTranslation()
  const [farm, setFarm] = useState("")
  const [owner, setOwner] = useState("")
  const [phone, setPhone] = useState("")
  const [email, setEmail] = useState("")
  const [workspaces, setWorkspaces] = useState<Client["workspaces"]>("farm")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  async function submit() {
    setSaving(true)
    setErrors({})
    try {
      const result = await apiSend<{ client: Client; email_sent: boolean; set_password_url: string }>("POST", "/v1/admin/clients", {
        farm_name: farm.trim(),
        owner_name: owner.trim(),
        owner_email: email.trim(),
        owner_phone: phone.trim() === "" ? null : phone.trim(),
        workspaces,
        language: i18n.resolvedLanguage,
      })
      onCreated(result.email_sent ? t("admin.created", { email: result.client.owner.email }) : result.set_password_url)
      setFarm("")
      setOwner("")
      setPhone("")
      setEmail("")
      onClose()
    } catch (error) {
      if (error instanceof ApiError) {
        const map: Record<string, string> = {}
        for (const [field, code] of Object.entries(error.fields)) map[field] = `admin.errors.${code.replace(/\./g, "_")}`
        setErrors(Object.keys(map).length > 0 ? map : { form: "admin.errors.save" })
      } else setErrors({ form: "admin.errors.save" })
    } finally {
      setSaving(false)
    }
  }
  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy="new-client-title"
      title={t("admin.newClient")}
      sub={t("admin.newClientSub")}
      footer={
        <>
          {errors.form !== undefined ? <p className="me-auto self-center text-[12px] text-red">{t(errors.form)}</p> : null}
          <button type="button" className={outlineBtn} onClick={onClose} disabled={saving}>
            {t("journal.cancel")}
          </button>
          <button type="button" className={`${primaryBtn} disabled:opacity-60`} onClick={() => void submit()} disabled={saving}>
            {t("admin.createAndInvite")}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <label>
          <FieldLabel label={t("admin.farmName")} tag="required" />
          <input className={fieldClass} value={farm} onChange={(e) => setFarm(e.target.value)} />
          <FieldError message={errors.farm_name} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>
            <FieldLabel label={t("admin.ownerName")} tag="required" />
            <input className={fieldClass} value={owner} onChange={(e) => setOwner(e.target.value)} />
            <FieldError message={errors.owner_name} />
          </label>
          <label>
            <FieldLabel label={t("admin.ownerPhone")} tag="optional" />
            <input className={fieldClass} value={phone} dir="ltr" inputMode="tel" placeholder="+213…" onChange={(e) => setPhone(e.target.value)} />
            <FieldError message={errors.owner_phone} />
          </label>
        </div>
        <label>
          <FieldLabel label={t("admin.ownerEmail")} tag="required" />
          <input className={fieldClass} value={email} dir="ltr" type="email" onChange={(e) => setEmail(e.target.value)} />
          <FieldError message={errors.owner_email} />
        </label>
        <div>
          <FieldLabel label={t("admin.workspaces")} />
          <div className="flex flex-wrap gap-2">
            {(["farm", "greenhouse", "both"] as const).map((item) => (
              <ChoiceChip key={item} selected={workspaces === item} onClick={() => setWorkspaces(item)}>
                {t(`admin.ws.${item}`)}
              </ChoiceChip>
            ))}
          </div>
        </div>
      </div>
    </Modal>
  )
}

/** Shared admin console (D-AD-01): every client, read-only view, reset, suspend, logo. */
export function AdminPage() {
  const { t, i18n } = useTranslation()
  const lang = i18n.resolvedLanguage ?? "fr"
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { user, logout, chooseFarm, sessionPending } = useAuth()
  const [query, setQuery] = useState("")
  const [filter, setFilter] = useState<Filter>("all")
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [newOpen, setNewOpen] = useState(false)
  const [suspending, setSuspending] = useState<Client | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const clientsQuery = useQuery({
    queryKey: ["admin", "clients"],
    queryFn: () => apiGet<{ clients: Client[] }>("/v1/admin/clients"),
    enabled: user?.role === "admin",
  })
  const clients = clientsQuery.data?.clients ?? []
  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return clients.filter((c) => {
      if (needle && !c.farm_name.toLowerCase().includes(needle) && !c.owner.email.includes(needle)) return false
      if (filter === "active") return c.status === "active"
      if (filter === "attention") return c.status === "setup_not_finished" || c.status === "no_sign_in"
      if (filter === "suspended") return c.status === "suspended"
      return true
    })
  }, [clients, query, filter])
  const selected = clients.find((c) => c.farm_id === selectedId) ?? null
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin", "clients"] })

  if (!sessionPending && user === null) {
    return <Navigate to="/login" replace />
  }
  if (user !== null && user.role !== "admin") {
    return <p className="p-8 text-center text-mut">{t("admin.notAdmin")}</p>
  }

  async function reset(client: Client) {
    try {
      const result = await apiSend<{ email_sent: boolean; reset_url: string }>("POST", `/v1/admin/users/${client.owner.id}/password-reset`)
      setNotice(result.email_sent ? t("admin.resetSent", { email: client.owner.email }) : result.reset_url)
    } catch {
      setNotice(t("admin.errors.save"))
    }
  }
  async function setSuspended(client: Client, on: boolean) {
    await apiSend(on ? "POST" : "DELETE", `/v1/admin/farms/${client.farm_id}/suspend`)
    setSuspending(null)
    refresh()
  }
  async function uploadLogo(client: Client, file: File | undefined) {
    if (file === undefined) return
    const form = new FormData()
    form.append("file", file)
    try {
      await apiUpload(`/v1/admin/farms/${client.farm_id}/logo`, form, undefined, { method: "PUT" })
      setNotice(t("admin.logoSaved"))
      refresh()
    } catch {
      setNotice(t("admin.errors.logo"))
    }
  }

  const stats = [
    { label: t("admin.stats.clients"), value: clients.length },
    { label: t("admin.stats.attention"), value: clients.filter((c) => c.status === "setup_not_finished" || c.status === "no_sign_in").length },
    { label: t("admin.stats.suspended"), value: clients.filter((c) => c.status === "suspended").length },
  ]

  return (
    <div className="grid min-h-dvh grid-cols-1 bg-bg text-text lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="hidden flex-col border-e border-line bg-white px-3 pb-3 lg:flex">
        <div className="flex h-16 items-center gap-2.5">
          <LogoMark size={30} />
          <span className="text-[15px] font-bold">{t("app.name")}</span>
          <span className="rounded-full bg-pri px-2 py-0.5 text-[12px] font-bold text-white">{t("admin.badge")}</span>
        </div>
        <div className="flex h-10 items-center gap-2 rounded-[10px] bg-mint px-3 text-[13px] font-semibold text-pri">
          <Users className="size-4" aria-hidden="true" />
          {t("admin.clients")}
        </div>
        <div className="flex-1" />
        <button type="button" className="flex h-11 items-center gap-2 px-3 text-[13px] text-mut" onClick={logout}>
          <LogOut className="size-4" aria-hidden="true" />
          {t("menu.logout")}
        </button>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="flex items-center gap-3 border-b border-line bg-white px-4 py-3 pt-[max(0.75rem,env(safe-area-inset-top))] lg:px-8">
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-bold">{t("admin.console")}</p>
            <p className="truncate text-[12px] text-mut" dir="ltr">
              {user?.email}
            </p>
          </div>
          <LangSwitcher />
          <button type="button" className={`${outlineBtn} lg:hidden`} onClick={logout}>
            {t("menu.logout")}
          </button>
        </header>
        <main className="flex flex-col gap-4 px-4 py-5 lg:px-8">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-[24px] font-bold">{t("admin.clients")}</h1>
              <p className="text-[13px] text-mut">{t("admin.sub", { total: clients.length })}</p>
            </div>
            <button type="button" className={primaryBtn} onClick={() => setNewOpen(true)}>
              {t("admin.newClientButton")}
            </button>
          </div>
          {notice !== null ? (
            <div role="status" className="flex items-start justify-between gap-3 rounded-2xl bg-mint px-4 py-3 text-[13px]">
              <p className="min-w-0 break-all" dir={notice.startsWith("http") ? "ltr" : undefined}>
                {notice}
              </p>
              <button type="button" className="text-[13px] font-semibold text-pri" onClick={() => setNotice(null)}>
                {t("admin.dismiss")}
              </button>
            </div>
          ) : null}
          <div className="grid grid-cols-3 gap-3">
            {stats.map((stat) => (
              <div key={stat.label} className="rounded-xl border border-line bg-white p-3">
                <p className="text-[20px] font-bold" dir="ltr">
                  {stat.value}
                </p>
                <p className="text-[12px] text-mut">{stat.label}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
            <section className={cardClass}>
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <span className="relative min-w-[200px] flex-1">
                  <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-mut" aria-hidden="true" />
                  <input className={`${fieldClass} ps-9`} placeholder={t("admin.search")} value={query} onChange={(e) => setQuery(e.target.value)} />
                </span>
                {(["all", "active", "attention", "suspended"] as const).map((item) => (
                  <ChoiceChip key={item} selected={filter === item} onClick={() => setFilter(item)}>
                    {t(`admin.filter.${item}`)}
                  </ChoiceChip>
                ))}
              </div>
              {clientsQuery.isLoading ? (
                <p className="py-8 text-center text-mut">{t("common.loading")}</p>
              ) : shown.length === 0 ? (
                <p className="py-8 text-center text-mut">{t("admin.none")}</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-[13px]">
                    <thead className="text-[12px] uppercase tracking-wide text-mut">
                      <tr className="border-b border-line">
                        <th className="py-2 text-start font-semibold">{t("admin.colFarm")}</th>
                        <th className="py-2 text-start font-semibold">{t("admin.colWorkspace")}</th>
                        <th className="py-2 text-start font-semibold">{t("admin.colLastActive")}</th>
                        <th className="py-2 text-start font-semibold">{t("admin.colStatus")}</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {shown.map((c) => (
                        <tr
                          key={c.farm_id}
                          className={`cursor-pointer border-b border-line last:border-b-0 hover:bg-[#F9FAFB] ${selectedId === c.farm_id ? "bg-[#F3F7F4]" : ""}`}
                          onClick={() => setSelectedId(c.farm_id)}
                        >
                          <td className="py-3">
                            <p className="font-semibold">{c.farm_name}</p>
                            <p className="text-[12px] text-mut" dir="ltr">
                              {c.owner.email}
                            </p>
                          </td>
                          <td className="py-3">{t(`admin.ws.${c.workspaces}`)}</td>
                          <td className="py-3">{relative(c.last_sign_in_at, lang, t)}</td>
                          <td className="py-3">
                            <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${STATUS_CLASS[c.status]}`}>
                              {t(`admin.status.${c.status}`)}
                            </span>
                          </td>
                          <td className="py-3 text-end text-mut">
                            <ChevronRight className="inline size-4 rtl:rotate-180" aria-hidden="true" />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
            {selected !== null ? (
              <section className={`${cardClass} flex flex-col gap-3 self-start`}>
                <div>
                  <p className="text-[16px] font-bold">{selected.farm_name}</p>
                  <p className="text-[12px] text-mut">
                    {t("admin.detailLine", { ws: t(`admin.ws.${selected.workspaces}`), blocks: selected.blocks, users: selected.people })}
                  </p>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[13px]">
                  <dt className="text-mut">{t("admin.owner")}</dt>
                  <dd>{selected.owner.name ?? "—"}</dd>
                  <dt className="text-mut">{t("admin.ownerEmail")}</dt>
                  <dd className="break-all" dir="ltr">
                    {selected.owner.email}
                  </dd>
                  <dt className="text-mut">{t("admin.created")}</dt>
                  <dd>{formatDate(selected.created_at.slice(0, 10), lang)}</dd>
                  <dt className="text-mut">{t("admin.lastSignIn")}</dt>
                  <dd>{relative(selected.last_sign_in_at, lang, t)}</dd>
                  <dt className="text-mut">{t("admin.users")}</dt>
                  <dd dir="ltr">{selected.logins}</dd>
                </dl>
                <button
                  type="button"
                  className={primaryBtn}
                  onClick={() => {
                    chooseFarm(selected.farm_id)
                    void navigate("/today")
                  }}
                >
                  {t("admin.openReadOnly")}
                </button>
                <button type="button" className={outlineBtn} onClick={() => void reset(selected)}>
                  {t("admin.sendReset")}
                </button>
                <label className={`${outlineBtn} inline-flex cursor-pointer items-center justify-center`}>
                  {t(selected.has_logo ? "admin.replaceLogo" : "admin.uploadLogo")}
                  <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(e) => void uploadLogo(selected, e.target.files?.[0])} />
                </label>
                {selected.suspended ? (
                  <button type="button" className={outlineBtn} onClick={() => void setSuspended(selected, false)}>
                    {t("admin.reactivate")}
                  </button>
                ) : (
                  <button type="button" className="h-9 rounded-full border border-[#FECACA] px-4 text-[13px] font-semibold text-red" onClick={() => setSuspending(selected)}>
                    {t("admin.suspend")}
                  </button>
                )}
                <p className="text-[12px] text-mut">{t("admin.readOnlyNote")}</p>
              </section>
            ) : null}
          </div>
        </main>
      </div>
      <NewClientDialog open={newOpen} onClose={() => setNewOpen(false)} onCreated={(text) => { setNotice(text); refresh() }} />
      <Modal
        open={suspending !== null}
        onClose={() => setSuspending(null)}
        labelledBy="suspend-title"
        title={t("admin.suspendTitle", { farm: suspending?.farm_name ?? "" })}
        sub={t("admin.suspendSub", { users: (suspending?.logins ?? 0) + 1 })}
        footer={
          <>
            <button type="button" className={outlineBtn} onClick={() => setSuspending(null)}>
              {t("journal.cancel")}
            </button>
            <button
              type="button"
              className="h-9 rounded-full bg-red px-4 text-[13px] font-semibold text-white"
              onClick={() => suspending !== null && void setSuspended(suspending, true)}
            >
              {t("admin.suspend")}
            </button>
          </>
        }
      >
        <span />
      </Modal>
    </div>
  )
}
