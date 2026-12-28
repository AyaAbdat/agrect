import { Bell, BookOpen, House, LayoutGrid, Plus } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { NavLink } from "react-router"
import { useAuth } from "./auth"
import { INSTANT } from "./ScreenMotion"
import { blockNavFor, navAllowed } from "./navigation"
import { flushOutbox, removeOutboxItem, retryOutboxItem } from "../lib/outbox"
import { useOnline, useOutboxItems } from "../lib/useOutbox"

const tabClass = (active: boolean) =>
  `flex min-w-0 flex-1 flex-col items-center gap-0.5 py-1.5 text-[12px] font-semibold ${
    active ? "text-pri" : "text-mut"
  }`

/** Bottom tab bar on phones (D-121): Today, Blocks, Capture, Journal, Alerts. */
export function MobileTabs({ blockId, onCapture }: { blockId: string | null; onCapture: () => void }) {
  const { t } = useTranslation()
  const journalTo = blockId === null ? "/blocks" : `/blocks/${blockId}/journal`
  return (
    <nav
      aria-label={t("mobile.tabs")}
      className="relative z-20 flex items-end border-t border-line bg-white px-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] lg:hidden"
    >
      <NavLink to="/today" state={INSTANT} className={({ isActive }) => tabClass(isActive)}>
        <House className="size-5" aria-hidden="true" />
        <span className="truncate">{t("mobile.today")}</span>
      </NavLink>
      <NavLink to="/blocks" end state={INSTANT} className={({ isActive }) => tabClass(isActive)}>
        <LayoutGrid className="size-5" aria-hidden="true" />
        <span className="truncate">{t("mobile.blocks")}</span>
      </NavLink>
      <button type="button" onClick={onCapture} className="flex min-w-0 flex-1 flex-col items-center gap-0.5 pb-1.5">
        <span className="-mt-5 flex size-12 items-center justify-center rounded-full bg-pri text-white shadow-md">
          <Plus className="size-6" aria-hidden="true" />
        </span>
        <span className="text-[12px] font-semibold text-pri">{t("mobile.capture")}</span>
      </button>
      <NavLink
        to={journalTo}
        state={INSTANT}
        className={({ isActive }) => tabClass(isActive && blockId !== null)}
      >
        <BookOpen className="size-5" aria-hidden="true" />
        <span className="truncate">{t("mobile.journal")}</span>
      </NavLink>
      <NavLink to="/alerts" state={INSTANT} className={({ isActive }) => tabClass(isActive)}>
        <Bell className="size-5" aria-hidden="true" />
        <span className="truncate">{t("mobile.alerts")}</span>
      </NavLink>
    </nav>
  )
}

/** Shows when the device is offline or entries wait to be sent (D-122). */
export function OfflineBanner() {
  const { t } = useTranslation()
  const online = useOnline()
  const items = useOutboxItems()
  const [open, setOpen] = useState(false)
  const failed = items.filter((item) => item.error !== undefined)
  const waiting = items.length - failed.length
  if (online && items.length === 0) return null
  return (
    <section className="rounded-xl border border-[#F5D58A] bg-[#FFF8E6] px-3 py-2 text-[13px] text-[#8A5A00]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">
          {online ? t("mobile.waiting", { count: waiting }) : t("mobile.offline", { count: waiting })}
          {failed.length > 0 ? ` · ${t("mobile.failed", { count: failed.length })}` : ""}
        </p>
        <div className="flex gap-3">
          {items.length > 0 ? (
            <button type="button" className="font-semibold underline" onClick={() => setOpen(!open)}>
              {open ? t("mobile.hide") : t("mobile.show")}
            </button>
          ) : null}
          {online && waiting > 0 ? (
            <button type="button" className="font-semibold underline" onClick={() => void flushOutbox()}>
              {t("mobile.sendNow")}
            </button>
          ) : null}
        </div>
      </div>
      {open ? (
        <ul className="mt-2 flex flex-col gap-1.5">
          {items.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-2 rounded-lg bg-white/70 px-2 py-1.5">
              <span className="min-w-0 truncate">
                {item.label}
                {item.error !== undefined ? (
                  <span className="ms-1 font-semibold text-red">· {t(item.error, { defaultValue: t("mobile.refused") })}</span>
                ) : null}
              </span>
              {item.error !== undefined ? (
                <span className="flex shrink-0 gap-2">
                  <button type="button" className="font-semibold underline" onClick={() => void retryOutboxItem(item.id)}>
                    {t("mobile.retry")}
                  </button>
                  <button type="button" className="underline" onClick={() => void removeOutboxItem(item.id)}>
                    {t("mobile.discard")}
                  </button>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

/** Block sections as scrolling tabs on phones, like the crop detail design. */
export function MobileBlockTabs({ blockId, kind }: { blockId: string; kind?: string }) {
  const { t } = useTranslation()
  const { access } = useAuth()
  // Same rule as the desktop sidebar: a chip shows only when the person's access allows it.
  const items = blockNavFor(kind).filter((item) => navAllowed(item, access.parts, access.actions))
  return (
    <nav
      aria-label={t("nav.block")}
      className="-mx-3 -my-1.5 flex gap-2 overflow-x-auto px-3 py-1.5 [scrollbar-width:none] lg:hidden"
    >
      {items.map((item) => (
        <NavLink
          key={item.segment}
          to={`/blocks/${blockId}/${item.segment}`}
          end={item.segment === "overview" || item.segment === "setup"}
          className={({ isActive }) =>
            `inline-flex h-8 shrink-0 items-center rounded-full px-3 text-[12px] font-semibold ${
              isActive ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white text-text"
            }`
          }
        >
          {t(item.labelKey)}
        </NavLink>
      ))}
    </nav>
  )
}
