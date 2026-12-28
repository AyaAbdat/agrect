import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { ChevronDown, Menu, Settings } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router"
import { activeLang, selectedBlockId, type BlockListItem } from "../features/blocks/types"
import { apiGet } from "../lib/api"
import { useAuth } from "./auth"
import { useInstallPrompt } from "./useInstallPrompt"
import { blockNav, blockNavFor, farmNav, navAllowed, plansNav } from "./navigation"
import { FarmBrand } from "./FarmBrand"
import { AlertsDrawer } from "../features/alerts/AlertsDrawer"
import { AlertsPill } from "../features/alerts/AlertsPill"
import { QuickCaptureDrawer } from "../features/captures/QuickCaptureDrawer"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { LANGS, isLang } from "../i18n"
import {
  navDisabledClass,
  navItemClass,
  sectionLabelClass,
} from "../lib/navStyles"
import { formatNumber } from "../lib/format"
import {
  UNIT_RAD_SUM_J_CM2,
  UNIT_RADIATION_W_M2,
  UNIT_RH_PERCENT,
  UNIT_TEMP_C,
  UNIT_WIND_M_S,
} from "../lib/units"
import { asNumber } from "../features/weather/format"
import type { NowOut } from "../features/weather/types"
import { showChecklist } from "../features/today/checklistVisibility"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { ScreenMotion } from "./ScreenMotion"
import { MobileBlockTabs, MobileTabs, OfflineBanner } from "./MobileChrome"

const pillClass =
  "inline-flex h-9 shrink-0 items-center rounded-full px-3.5 text-[12px] font-semibold"

function OutsideStrip({ farmId }: { farmId: string | null }) {
  const { t, i18n } = useTranslation()
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const nowQuery = useQuery({
    queryKey: ["weather", farmId, "now"],
    queryFn: () => apiGet<NowOut>(`/v1/farms/${farmId}/weather/now`),
    enabled: farmId !== null,
    refetchInterval: 10 * 60 * 1000,
  })
  const now = nowQuery.data
  const ready = now !== undefined
  function show(value: string | null | undefined, digits: number): string {
    if (!ready) return formatNumber(null, digits, lang)
    return formatNumber(asNumber(value), digits, lang)
  }
  const parts = [
    { label: t("top.outside"), value: show(now?.temp_c, 1), unit: UNIT_TEMP_C },
    { label: t("top.rh"), value: show(now?.rh_pct, 0), unit: UNIT_RH_PERCENT },
    { label: t("top.wind"), value: show(now?.wind_ms, 1), unit: UNIT_WIND_M_S },
    { label: t("top.radiation"), value: show(now?.rad_wm2, 0), unit: UNIT_RADIATION_W_M2 },
    { label: t("top.sumToday"), value: show(now?.rad_sum_jcm2_today, 0), unit: UNIT_RAD_SUM_J_CM2 },
  ]
  return (
    <div className={`${pillClass} min-w-0 gap-1 overflow-x-auto border border-line`}>
      {parts.map((part, index) => (
        <span key={part.label} className="inline-flex items-center gap-1">
          {index > 0 ? <span className="text-mut">·</span> : null}
          <span className="text-mut">{part.label}</span>
          <span>{part.value}</span>
          <span>{part.unit}</span>
        </span>
      ))}
    </div>
  )
}

export function AppShell() {
  const { t, i18n } = useTranslation()
  const { user, logout, currentFarmId, access, isAdmin, chooseFarm } = useAuth()
  const allowed = (item: Parameters<typeof navAllowed>[0]) =>
    navAllowed(item, access.parts, access.actions)
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const blocksQuery = useQuery({
    queryKey: ["blocks", currentFarmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${currentFarmId}/blocks`),
    enabled: currentFarmId !== null,
  })
  const blocks = blocksQuery.data ?? []
  const chosenId = selectedBlockId(pathname)
  const selected = blocks.find((block) => block.id === chosenId) ?? null
  const avatar =
    user !== null && user.email.length > 0
      ? user.email.charAt(0).toUpperCase()
      : t("common.missing")
  const [captureOpen, setCaptureOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [alertsOpen, setAlertsOpen] = useState(false)
  const { canInstall, install } = useInstallPrompt()
  const settingsActive = pathname.startsWith("/settings")
  const language = isLang(i18n.resolvedLanguage)
    ? i18n.resolvedLanguage
    : isLang(i18n.language)
      ? i18n.language
      : "fr"

  const navList = (
    <>
          <p className={sectionLabelClass}>{t("nav.farm")}</p>
          {farmNav.filter(allowed).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to !== "/station"}
              className={({ isActive }) => navItemClass(isActive)}
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
          {blockNav.some(allowed) ? <p className={sectionLabelClass}>{t("nav.block")}</p> : null}
          {blocks.length === 0 ? (
            <Select disabled value={null}>
              <SelectTrigger className="mb-1 h-[34px] w-full rounded-[10px] border-line bg-[#F9FAFB] text-[12px] text-mut disabled:cursor-not-allowed disabled:opacity-100">
                <SelectValue placeholder={t("nav.noBlocks")} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">{t("nav.noBlocks")}</SelectItem>
              </SelectContent>
            </Select>
          ) : (
            <Select
              value={selected?.id ?? null}
              items={Object.fromEntries(blocks.map((block) => [block.id, block.name]))}
              onValueChange={(value) => {
                if (value !== null) void navigate(`/blocks/${value}/overview`)
              }}
            >
              <SelectTrigger className="mb-1 h-[34px] w-full rounded-[10px] border-line bg-white text-[12px]">
                <SelectValue placeholder={t("nav.chooseBlock")} />
              </SelectTrigger>
              <SelectContent>
                {blocks.map((block) => (
                  <SelectItem key={block.id} value={block.id}>
                    {block.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {blockNavFor(selected?.irrigation_kind).filter(allowed).map((item) =>
            selected === null ? (
              <div key={item.segment} className={navDisabledClass}>
                {t(item.labelKey)}
              </div>
            ) : (
              <NavLink
                key={item.segment}
                to={`/blocks/${selected.id}/${item.segment}`}
                end={
                  item.segment !== "weather" &&
                  item.segment !== "soil-water" &&
                  item.segment !== "stages" &&
                  item.segment !== "pivot-settings"
                }
                className={({ isActive }) => navItemClass(isActive)}
              >
                {t(item.labelKey)}
              </NavLink>
            ),
          )}
          {plansNav.some(allowed) ? <p className={sectionLabelClass}>{t("nav.plansAndTeam")}</p> : null}
          {plansNav.filter(allowed).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to !== "/team"}
              className={({ isActive }) => navItemClass(isActive)}
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
    </>
  )

  return (
    <div className="grid h-dvh grid-cols-1 grid-rows-[auto_minmax(0,1fr)_auto] bg-bg text-text lg:min-w-[1100px] lg:grid-cols-[240px_minmax(0,1fr)] lg:grid-rows-[64px_minmax(0,1fr)]">
      <aside className="row-span-2 hidden h-full flex-col border-e border-line bg-white px-3 pb-3 lg:flex">
        <div className="flex h-16 shrink-0 items-center gap-2.5">
          <FarmBrand />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {navList}
        </div>
        <div className="shrink-0 border-t border-line pt-2">
          <NavLink
            to="/settings/workspace"
            className={() => navItemClass(settingsActive)}
          >
            <Settings className="me-2 size-4" aria-hidden="true" />
            {t("nav.settings")}
          </NavLink>
        </div>
      </aside>
      <header className="flex min-w-0 items-center gap-2 border-b border-line bg-white px-3 py-2 pt-[max(0.5rem,env(safe-area-inset-top))] lg:gap-3 lg:py-0 lg:ps-8 lg:pe-6">
        <button
          type="button"
          aria-label={t("mobile.menu")}
          className="flex size-9 shrink-0 items-center justify-center rounded-full border border-line lg:hidden"
          onClick={() => setMenuOpen(true)}
        >
          <Menu className="size-5" aria-hidden="true" />
        </button>
        <Link to="/blocks" className={`${pillClass} min-w-0 gap-1 bg-mint text-pri lg:pointer-events-none`}>
          <span className="truncate">
          {/^\/blocks\/[^/]+\//.test(pathname) && selected !== null
            ? selected.name
            : t("top.allBlocks")}
          </span>
          <ChevronDown className="size-4 shrink-0" aria-hidden="true" />
        </Link>
        <div className="hidden min-w-0 xl:flex">
          <OutsideStrip farmId={currentFarmId} />
        </div>
        <div className="flex-1" />
        <button
          type="button"
          className={`${pillClass} border border-[#C7D2C9] text-pri max-lg:hidden`}
          onClick={() => setCaptureOpen(true)}
        >
          {t("top.capture")}
        </button>
        <Link to="/ask" className={`${pillClass} bg-pri font-bold text-white max-lg:hidden`}>
          {t("top.ask")}
        </Link>
        <AlertsPill farmId={currentFarmId} onClick={() => setAlertsOpen(true)} />
        <DropdownMenu>
          <DropdownMenuTrigger className="flex size-9 shrink-0 items-center justify-center rounded-full border border-line bg-[#F1F3F2] text-[12px] font-semibold">
            {avatar}
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="min-w-44">
            <DropdownMenuRadioGroup
              value={language}
              onValueChange={(value: string) => {
                if (isLang(value)) void i18n.changeLanguage(value)
              }}
            >
              <DropdownMenuLabel>{t("menu.language")}</DropdownMenuLabel>
              {LANGS.map((code) => (
                <DropdownMenuRadioItem key={code} value={code}>
                  {t(`menu.${code}`)}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
            <DropdownMenuSeparator />
            {currentFarmId !== null ? (
              <DropdownMenuItem
                onClick={() => {
                  showChecklist(currentFarmId)
                  if (pathname !== "/today") void navigate("/today")
                }}
              >
                {t("menu.showChecklist")}
              </DropdownMenuItem>
            ) : null}
            {isAdmin ? (
              <DropdownMenuItem
                onClick={() => {
                  chooseFarm(null)
                  void navigate("/admin")
                }}
              >
                {t("admin.backToClients")}
              </DropdownMenuItem>
            ) : null}
            {!isAdmin && user !== null && user.farms.length > 1
              ? user.farms
                  .filter((farm) => farm.id !== currentFarmId)
                  .map((farm) => (
                    <DropdownMenuItem
                      key={farm.id}
                      onClick={() => {
                        chooseFarm(farm.id)
                        void navigate("/today")
                      }}
                    >
                      {t("menu.switchFarm", { name: farm.name })}
                    </DropdownMenuItem>
                  ))
              : null}
            {canInstall ? (
              <DropdownMenuItem onClick={install}>{t("menu.install")}</DropdownMenuItem>
            ) : null}
            <DropdownMenuItem onClick={() => logout()}>
              {t("menu.logout")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </header>
      <main className="min-h-0 overflow-y-auto px-3 pt-4 pb-8 lg:px-8 lg:pt-7 lg:pb-12">
        <div className="flex w-full max-w-[1136px] flex-col gap-4 lg:gap-5">
          <OfflineBanner />
          {access.read_only ? (
            <div className="rounded-xl bg-[#FEF3C7] px-4 py-2 text-[13px] font-semibold text-amb">
              {t("admin.readOnlyBanner")}
            </div>
          ) : null}
          {selected !== null && /^\/blocks\/[^/]+\/[^/]+/.test(pathname) && !pathname.endsWith("/print") ? (
            <MobileBlockTabs blockId={selected.id} kind={selected.irrigation_kind} />
          ) : null}
          <ScreenMotion className="flex min-w-0 flex-col gap-4 lg:gap-5">
            <Outlet />
          </ScreenMotion>
        </div>
      </main>
      <MobileTabs
        blockId={selected?.id ?? null}
        onCapture={() => setCaptureOpen(true)}
      />
      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent side={i18n.dir() === "rtl" ? "right" : "left"} className="w-[86vw] max-w-[320px] gap-0 overflow-y-auto p-3 pt-[max(0.75rem,env(safe-area-inset-top))]">
          <SheetTitle className="flex items-center gap-2.5 py-2 pe-10">
            <FarmBrand />
          </SheetTitle>
          <div onClick={(event) => {
            if ((event.target as HTMLElement).closest("a") !== null) setMenuOpen(false)
          }}>
            {navList}
            <div className="mt-2 border-t border-line pt-2">
              <NavLink to="/settings/workspace" className={() => navItemClass(settingsActive)}>
                <Settings className="me-2 size-4" aria-hidden="true" />
                {t("nav.settings")}
              </NavLink>
            </div>
          </div>
        </SheetContent>
      </Sheet>
      <QuickCaptureDrawer
        open={captureOpen}
        onOpenChange={setCaptureOpen}
        farmId={currentFarmId}
        blocks={blocks}
        defaultBlockId={selected?.id ?? null}
      />
      <AlertsDrawer
        open={alertsOpen}
        onOpenChange={setAlertsOpen}
        farmId={currentFarmId}
        blocks={blocks}
        selectedBlock={selected}
      />
    </div>
  )
}
