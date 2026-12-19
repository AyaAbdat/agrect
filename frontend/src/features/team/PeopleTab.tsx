import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { Check, Copy } from "lucide-react"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useAuth } from "../../app/auth"
import { ApiError, apiGet, apiSend } from "../../lib/api"
import { canAdd } from "../../lib/access"
import { initials, useAuthImage } from "../../lib/useAuthImage"
import type { BlockListItem } from "../blocks/types"
import { LoadError, PageSkeleton, cardClass, outlineBtn, primaryBtn } from "../weather/ui"
import { EditAccessDialog, InviteDialog } from "./AccessDialogs"
import { canSeeSummary } from "./AccessForm"
import { teamErrorKey } from "./errors"
import type { InviteResult, PeopleList, Worker } from "./types"
import { WorkerDrawer } from "./WorkerDrawer"

function daysLeft(iso: string | null | undefined): number {
  if (!iso) return 0
  return Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000))
}

export function PersonAvatar({ farmId, person, size = 32 }: { farmId: string; person: Worker; size?: number }) {
  const photo = useAuthImage(
    person.has_photo === true || person.status === "active" ? `/v1/farms/${farmId}/people/${person.id}/photo` : null,
    person.version,
  )
  return photo !== null ? (
    <img src={photo} alt="" className="shrink-0 rounded-full object-cover" style={{ width: size, height: size }} />
  ) : (
    <span
      className="flex shrink-0 items-center justify-center rounded-full bg-mint text-[12px] font-bold text-pri"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {initials(person.name)}
    </span>
  )
}

function StatusPill({ person }: { person: Worker }) {
  const { t } = useTranslation()
  const status = person.status ?? "no_app"
  if (status === "active") {
    return <span className="rounded-full bg-mint px-2 py-0.5 text-[12px] font-semibold text-pri">{t("access.status.active")}</span>
  }
  if (status === "invited") {
    return (
      <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">
        {t("access.status.invited", { days: daysLeft(person.invite_expires_at) })}
      </span>
    )
  }
  if (status === "removed") {
    return <span className="rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[12px] font-semibold text-mut">{t("access.status.removed")}</span>
  }
  return <span className="rounded-full bg-[#F3F4F6] px-2 py-0.5 text-[12px] font-semibold text-mut">{t("access.status.noApp")}</span>
}

function CopyLink({ url }: { url: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  return (
    <div className="mt-2 flex items-center gap-2">
      <input readOnly value={url} dir="ltr" className="h-9 min-w-0 flex-1 rounded-[10px] border border-line bg-white px-3 text-[12px]" />
      <button
        type="button"
        className={`${outlineBtn} inline-flex items-center gap-1.5`}
        onClick={() => {
          void navigator.clipboard?.writeText(url).then(() => setCopied(true))
        }}
      >
        {copied ? <Check className="size-4" aria-hidden="true" /> : <Copy className="size-4" aria-hidden="true" />}
        {t(copied ? "access.copied" : "access.copyLink")}
      </button>
    </div>
  )
}

/** Team › People (D-TI-01): invite staff, edit access, staff without the app. */
export function PeopleTab() {
  const { t } = useTranslation()
  const { currentFarmId, access } = useAuth()
  const queryClient = useQueryClient()
  const farmId = currentFarmId
  const isOwner = access.kind === "owner"
  const mayAdd = canAdd(access, "team_tasks")
  const [inviteOpen, setInviteOpen] = useState(false)
  const [editing, setEditing] = useState<Worker | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerWorker, setDrawerWorker] = useState<Worker | null>(null)
  const [lastInvite, setLastInvite] = useState<InviteResult | null>(null)
  const [rowError, setRowError] = useState<string | null>(null)

  const peopleQuery = useQuery({
    queryKey: ["people", farmId],
    queryFn: () => apiGet<PeopleList>(`/v1/farms/${farmId}/people`),
    enabled: farmId !== null,
  })
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<{ name: string }>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== null && access.parts.includes("blocks_maps"),
  })

  if (farmId === null) return null
  if (peopleQuery.isLoading) return <PageSkeleton />
  if (peopleQuery.isError || peopleQuery.data === undefined) {
    return <LoadError onRetry={() => void peopleQuery.refetch()} />
  }
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["people", farmId] })
    void queryClient.invalidateQueries({ queryKey: ["workers", farmId] })
  }
  const people = peopleQuery.data.people.map((row) => row.worker).filter((p) => p.status !== "removed")
  const removed = peopleQuery.data.people.map((row) => row.worker).filter((p) => p.status === "removed")
  const blocks = (blocksQuery.data ?? []).map((block) => ({ id: block.id, name: block.name }))

  async function resend(person: Worker) {
    setRowError(null)
    try {
      const result = await apiSend<InviteResult>("POST", `/v1/farms/${farmId}/people/${person.id}/invite/resend`)
      setLastInvite(result)
      refresh()
    } catch (error) {
      setRowError(error instanceof ApiError ? teamErrorKey(error.code) : "team.errors.save")
    }
  }

  function row(person: Worker) {
    const status = person.status ?? "no_app"
    return (
      <tr key={person.id} className="border-b border-line last:border-b-0">
        <td className="py-3">
          <div className="flex items-center gap-2.5">
            <PersonAvatar farmId={farmId ?? ""} person={person} />
            <div className="min-w-0">
              <Link to={`/team/people/${person.id}`} className="block truncate font-semibold text-pri hover:underline">
                {person.name}
              </Link>
              {person.email ? (
                <span className="block truncate text-[12px] text-mut" dir="ltr">
                  {person.email}
                </span>
              ) : null}
            </div>
          </div>
        </td>
        <td className="py-3">{t(`team.roles.${person.role}`)}</td>
        <td className="max-w-[240px] py-3 text-mut">
          {status === "no_app" ? t("access.noLogin") : canSeeSummary(person.access?.parts ?? [], t)}
        </td>
        <td className="py-3">
          <StatusPill person={person} />
        </td>
        <td className="py-3 text-end whitespace-nowrap">
          {isOwner && status === "invited" ? (
            <button type="button" className="me-3 text-[13px] font-semibold text-pri" onClick={() => void resend(person)}>
              {t("access.resend")}
            </button>
          ) : null}
          {isOwner && status !== "no_app" ? (
            <button type="button" className="text-[13px] font-semibold text-pri" onClick={() => setEditing(person)}>
              {t("access.editAccess")}
            </button>
          ) : null}
          {status === "no_app" && mayAdd ? (
            <DropdownMenu>
              <DropdownMenuTrigger
                className="inline-flex size-11 items-center justify-center rounded-full text-[16px] text-mut"
                aria-label={t("journal.rowMenu")}
              >
                ⋯
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem
                  onClick={() => {
                    setDrawerWorker(person)
                    setDrawerOpen(true)
                  }}
                >
                  {t("journal.edit")}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </td>
      </tr>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-end gap-2">
        {mayAdd ? (
          <button
            type="button"
            className={outlineBtn}
            onClick={() => {
              setDrawerWorker(null)
              setDrawerOpen(true)
            }}
          >
            {t("access.addWithoutApp")}
          </button>
        ) : null}
        {isOwner ? (
          <button type="button" className={primaryBtn} onClick={() => setInviteOpen(true)}>
            {t("access.inviteStaff")}
          </button>
        ) : null}
      </div>

      {lastInvite !== null ? (
        <div role="status" className="rounded-2xl bg-mint px-4 py-3 text-[13px]">
          <p className="font-bold text-pri">
            {lastInvite.email_sent
              ? t("access.inviteSent", { email: lastInvite.person.email ?? "" })
              : t("access.inviteNotEmailed", { name: lastInvite.person.first_name ?? lastInvite.person.name })}
          </p>
          {!lastInvite.email_sent ? <CopyLink url={lastInvite.invite_url} /> : null}
        </div>
      ) : null}
      {rowError !== null ? <p className="text-[12px] text-red">{t(rowError)}</p> : null}

      <section className={cardClass}>
        {people.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-6 py-16 text-center">
            <p className="text-[16px] font-bold">{t("access.emptyTitle")}</p>
            <p className="max-w-[420px] text-[13px] text-mut">{t("access.emptyText")}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-start text-[13px]">
              <thead className="text-[12px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 text-start font-semibold">{t("access.colPerson")}</th>
                  <th className="py-2 text-start font-semibold">{t("access.colJob")}</th>
                  <th className="py-2 text-start font-semibold">{t("access.colCanSee")}</th>
                  <th className="py-2 text-start font-semibold">{t("access.colStatus")}</th>
                  <th className="py-2 text-end font-semibold">
                    <span className="sr-only">{t("journal.rowMenu")}</span>
                  </th>
                </tr>
              </thead>
              <tbody>{people.map(row)}</tbody>
            </table>
          </div>
        )}
      </section>
      <p className="text-[12px] text-mut">{t("access.footnote")}</p>

      {removed.length > 0 ? (
        <details className="text-[13px]">
          <summary className="cursor-pointer text-mut">{t("access.removedPeople", { total: removed.length })}</summary>
          <ul className="mt-2 flex flex-col gap-1">
            {removed.map((person) => (
              <li key={person.id} className="text-mut">
                {person.name}
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <InviteDialog
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        farmId={farmId}
        farmName={farmQuery.data?.name ?? ""}
        blocks={blocks}
        onInvited={(result) => {
          setLastInvite(result)
          refresh()
        }}
      />
      <EditAccessDialog person={editing} onClose={() => setEditing(null)} farmId={farmId} blocks={blocks} onSaved={refresh} />
      <WorkerDrawer open={drawerOpen} onOpenChange={setDrawerOpen} farmId={farmId} worker={drawerWorker} onSaved={refresh} />
    </div>
  )
}
