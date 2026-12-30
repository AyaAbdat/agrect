import { lazy, Suspense, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Navigate, Route, Routes } from "react-router"
import { AppShell } from "./app/AppShell"
import { RequireAuth } from "./app/auth"
import { blockNav, farmNav, plansNav } from "./app/navigation"
import { LoginPage } from "./pages/LoginPage"
import { InvitePage, ResetPasswordPage } from "./pages/InvitePage"

const AdminPage = lazy(() =>
  import("./features/admin/AdminPage").then((m) => ({ default: m.AdminPage })),
)
const TodayPage = lazy(() =>
  import("./features/today/TodayPage").then((m) => ({ default: m.TodayPage })),
)
const BlocksPage = lazy(() =>
  import("./features/blocks/BlocksPage").then((m) => ({ default: m.BlocksPage })),
)
const BlockWizardPage = lazy(() =>
  import("./features/blocks/wizard/BlockWizardPage").then((m) => ({
    default: m.BlockWizardPage,
  })),
)
const PivotWizardPage = lazy(() =>
  import("./features/pivots/PivotWizardPage").then((m) => ({ default: m.PivotWizardPage })),
)
const PivotSettingsPage = lazy(() =>
  import("./features/pivots/PivotSettingsPage").then((m) => ({ default: m.PivotSettingsPage })),
)
const PivotLogsPage = lazy(() =>
  import("./features/pivots/PivotLogsPage").then((m) => ({ default: m.PivotLogsPage })),
)
const PivotCostsPage = lazy(() =>
  import("./features/pivots/PivotCostsPage").then((m) => ({ default: m.PivotCostsPage })),
)
const ComparePivotsPage = lazy(() =>
  import("./features/pivots/ComparePivotsPage").then((m) => ({ default: m.ComparePivotsPage })),
)
const BlockSetupPage = lazy(() =>
  import("./features/blocks/BlockSetupPage").then((m) => ({
    default: m.BlockSetupPage,
  })),
)
const OverviewPage = lazy(() =>
  import("./features/overview/OverviewPage").then((m) => ({
    default: m.OverviewPage,
  })),
)
const WeatherPage = lazy(() =>
  import("./features/weather/WeatherPage").then((m) => ({ default: m.WeatherPage })),
)
const WeatherAlertsPage = lazy(() =>
  import("./features/alerts/WeatherAlertsPage").then((m) => ({
    default: m.WeatherAlertsPage,
  })),
)
const DegreeDaysPage = lazy(() =>
  import("./features/weather/DegreeDaysPage").then((m) => ({
    default: m.DegreeDaysPage,
  })),
)
const DegreeDaySettingsPage = lazy(() =>
  import("./features/weather/DegreeDaySettingsPage").then((m) => ({
    default: m.DegreeDaySettingsPage,
  })),
)
const SoilWaterPage = lazy(() =>
  import("./features/soilwater/SoilWaterPage").then((m) => ({
    default: m.SoilWaterPage,
  })),
)
const SoilSetupPage = lazy(() =>
  import("./features/soilwater/SoilSetupPage").then((m) => ({
    default: m.SoilSetupPage,
  })),
)
const IrrigationSettingsPage = lazy(() =>
  import("./features/soilwater/IrrigationSettingsPage").then((m) => ({
    default: m.IrrigationSettingsPage,
  })),
)
const IrrigationLogPage = lazy(() =>
  import("./features/soilwater/IrrigationLogPage").then((m) => ({
    default: m.IrrigationLogPage,
  })),
)
const WaterBalancePage = lazy(() =>
  import("./features/soilwater/WaterBalancePage").then((m) => ({
    default: m.WaterBalancePage,
  })),
)
const SoilCheckPage = lazy(() =>
  import("./features/soilwater/SoilCheckPage").then((m) => ({
    default: m.SoilCheckPage,
  })),
)
const StagesPage = lazy(() =>
  import("./features/stages/StagesPage").then((m) => ({ default: m.StagesPage })),
)
const StageDetailPage = lazy(() =>
  import("./features/stages/StageDetailPage").then((m) => ({
    default: m.StageDetailPage,
  })),
)
const ModelSettingsPage = lazy(() =>
  import("./features/stages/ModelSettingsPage").then((m) => ({
    default: m.ModelSettingsPage,
  })),
)
const AllStagesPage = lazy(() =>
  import("./features/stages/AllStagesPage").then((m) => ({
    default: m.AllStagesPage,
  })),
)
const SettingsWorkspacePage = lazy(() =>
  import("./pages/SettingsWorkspacePage").then((m) => ({
    default: m.SettingsWorkspacePage,
  })),
)
const SettingsSectionPage = lazy(() =>
  import("./pages/SettingsSectionPage").then((m) => ({
    default: m.SettingsSectionPage,
  })),
)
const StationPage = lazy(() =>
  import("./features/station/StationPage").then((m) => ({ default: m.StationPage })),
)
const CapacityPage = lazy(() =>
  import("./features/station/CapacityPage").then((m) => ({ default: m.CapacityPage })),
)
const HarvestPage = lazy(() =>
  import("./features/harvest/HarvestPage").then((m) => ({ default: m.HarvestPage })),
)
const SeasonTimelinePage = lazy(() =>
  import("./features/timeline/SeasonTimelinePage").then((m) => ({
    default: m.SeasonTimelinePage,
  })),
)
const ComparePage = lazy(() =>
  import("./features/compare/ComparePage").then((m) => ({
    default: m.ComparePage,
  })),
)
const DashboardsPage = lazy(() =>
  import("./features/dashboards/DashboardsPage").then((m) => ({
    default: m.DashboardsPage,
  })),
)
const WeekReviewPage = lazy(() =>
  import("./features/weekreview/WeekReviewPage").then((m) => ({
    default: m.WeekReviewPage,
  })),
)
const JournalPage = lazy(() =>
  import("./features/journal/JournalPage").then((m) => ({ default: m.JournalPage })),
)
const JournalPrintPage = lazy(() =>
  import("./features/journal/JournalPrintPage").then((m) => ({
    default: m.JournalPrintPage,
  })),
)
const FarmCostsPage = lazy(() =>
  import("./features/costs/FarmCostsPage").then((m) => ({ default: m.FarmCostsPage })),
)
const BlockCostsPage = lazy(() =>
  import("./features/costs/BlockCostsPage").then((m) => ({ default: m.BlockCostsPage })),
)
const TeamPage = lazy(() =>
  import("./features/team/TeamPage").then((m) => ({ default: m.TeamPage })),
)
const PersonPage = lazy(() =>
  import("./features/team/PersonPage").then((m) => ({ default: m.PersonPage })),
)
const MapsPage = lazy(() =>
  import("./features/maps/MapsPage").then((m) => ({ default: m.MapsPage })),
)
const CatalogPage = lazy(() =>
  import("./features/catalog/CatalogPage").then((m) => ({ default: m.CatalogPage })),
)
const CompliancePage = lazy(() =>
  import("./features/compliance/CompliancePage").then((m) => ({ default: m.CompliancePage })),
)
const AlertsPage = lazy(() =>
  import("./features/alerts/AlertsPage").then((m) => ({ default: m.AlertsPage })),
)
const ParameterDetailPage = lazy(() =>
  import("./features/weather/ParameterDetailPage").then((m) => ({ default: m.ParameterDetailPage })),
)
const PestsPage = lazy(() =>
  import("./features/pests/PestsPage").then((m) => ({ default: m.PestsPage })),
)
const TrapPage = lazy(() => import("./features/pests/TrapPage").then((m) => ({ default: m.TrapPage })))
const PlanSeasonPage = lazy(() =>
  import("./features/planseason/PlanSeasonPage").then((m) => ({ default: m.PlanSeasonPage })),
)
// Scores belong to the greenhouse workspace only (urgent fix 1, 30 Dec 2026):
// the page and its API stay in the codebase, unreachable from open field.
const AuditPrintPage = lazy(() =>
  import("./features/compliance/AuditPrintPage").then((m) => ({ default: m.AuditPrintPage })),
)
const ExportPrintPage = lazy(() =>
  import("./features/exports/ExportPrintPage").then((m) => ({ default: m.ExportPrintPage })),
)
const RecordsPage = lazy(() =>
  import("./features/records/RecordsPage").then((m) => ({ default: m.RecordsPage })),
)
const PlansPage = lazy(() =>
  import("./features/plans/PlansPage").then((m) => ({ default: m.PlansPage })),
)
const MachineDetailPage = lazy(() =>
  import("./features/team/MachineDetailPage").then((m) => ({
    default: m.MachineDetailPage,
  })),
)
const PlaceholderPage = lazy(() =>
  import("./components/PlaceholderPage").then((m) => ({
    default: m.PlaceholderPage,
  })),
)

function RouteLoading() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-40 items-center justify-center text-mut">
      {t("common.loading")}
    </div>
  )
}

function suspended(node: ReactNode) {
  return <Suspense fallback={<RouteLoading />}>{node}</Suspense>
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/invite/:token" element={<InvitePage />} />
      <Route path="/reset-password/:token" element={<ResetPasswordPage />} />
      <Route path="/admin" element={suspended(<AdminPage />)} />
      <Route element={<RequireAuth />}>
        <Route
          path="/blocks/:blockId/journal/print"
          element={suspended(<JournalPrintPage />)}
        />
        <Route path="/compliance/audit-pack/print" element={suspended(<AuditPrintPage />)} />
        <Route path="/exports/print" element={suspended(<ExportPrintPage />)} />
        <Route element={<AppShell />}>
          <Route path="/today" element={suspended(<TodayPage />)} />
          <Route path="/station/capacity" element={suspended(<CapacityPage />)} />
          <Route path="/station" element={suspended(<StationPage />)} />
          <Route path="/season-timeline" element={suspended(<SeasonTimelinePage />)} />
          <Route path="/compare" element={suspended(<ComparePage />)} />
          <Route path="/dashboards" element={suspended(<DashboardsPage />)} />
          <Route path="/week-review" element={suspended(<WeekReviewPage />)} />
          <Route path="/harvest" element={suspended(<HarvestPage />)} />
          {farmNav
            // Only screens not built yet get a placeholder; built ones have their own route.
            .filter((item) => item.phase === "phase2")
            .map((item) => (
              <Route
                key={item.to}
                path={item.to}
                element={suspended(
                  <PlaceholderPage titleKey={item.labelKey} phase={item.phase} />,
                )}
              />
            ))}
          <Route path="/stages/settings" element={suspended(<ModelSettingsPage />)} />
          <Route path="/stages" element={suspended(<AllStagesPage />)} />
          <Route path="/blocks" element={suspended(<BlocksPage />)} />
          <Route path="/blocks/new" element={suspended(<BlockWizardPage />)} />
          <Route path="/blocks/new/pivot" element={suspended(<PivotWizardPage />)} />
          <Route path="/blocks/:blockId/pivot-setup" element={suspended(<PivotWizardPage />)} />
          <Route path="/blocks/:blockId/pivot-settings" element={suspended(<PivotSettingsPage />)} />
          <Route path="/blocks/:blockId/edit" element={suspended(<BlockWizardPage />)} />
          <Route path="/blocks/:blockId/setup" element={suspended(<BlockSetupPage />)} />
          <Route path="/blocks/:blockId/overview" element={suspended(<OverviewPage />)} />
          <Route
            path="/blocks/:blockId/weather/alerts"
            element={suspended(<WeatherAlertsPage />)}
          />
          <Route
            path="/blocks/:blockId/weather/degree-day-settings"
            element={suspended(<DegreeDaySettingsPage />)}
          />
          <Route
            path="/blocks/:blockId/weather/degree-days"
            element={suspended(<DegreeDaysPage />)}
          />
          <Route path="/blocks/:blockId/weather" element={suspended(<WeatherPage />)} />
          <Route path="/blocks/:blockId/soil-water" element={suspended(<SoilWaterPage />)} />
          <Route
            path="/blocks/:blockId/soil-water/soil"
            element={suspended(<SoilSetupPage />)}
          />
          <Route
            path="/blocks/:blockId/soil-water/settings"
            element={suspended(<IrrigationSettingsPage />)}
          />
          <Route
            path="/blocks/:blockId/soil-water/log"
            element={suspended(<IrrigationLogPage />)}
          />
          <Route
            path="/blocks/:blockId/soil-water/balance"
            element={suspended(<WaterBalancePage />)}
          />
          <Route
            path="/blocks/:blockId/soil-water/soil-check"
            element={suspended(<SoilCheckPage />)}
          />
          <Route
            path="/blocks/:blockId/stages/:stageDefId"
            element={suspended(<StageDetailPage />)}
          />
          <Route path="/blocks/:blockId/stages" element={suspended(<StagesPage />)} />
          <Route path="/blocks/:blockId/journal" element={suspended(<JournalPage />)} />
          <Route path="/blocks/:blockId/plan-season" element={suspended(<PlanSeasonPage />)} />
          <Route path="/blocks/:blockId/maps" element={suspended(<MapsPage />)} />
          <Route path="/blocks/:blockId/pests" element={suspended(<PestsPage />)} />
          <Route path="/blocks/:blockId/pests/traps/:trapId" element={suspended(<TrapPage />)} />
          <Route
            path="/blocks/:blockId/weather/param/:parameter"
            element={suspended(<ParameterDetailPage />)}
          />
          <Route path="/blocks/:blockId/costs" element={suspended(<BlockCostsPage />)} />
          <Route path="/catalog" element={suspended(<CatalogPage />)} />
          <Route path="/costs" element={suspended(<FarmCostsPage />)} />
          <Route path="/team/machines/:machineId" element={suspended(<MachineDetailPage />)} />
          <Route path="/team/people/:workerId" element={suspended(<PersonPage />)} />
          <Route path="/team" element={suspended(<TeamPage />)} />
          <Route path="/plans" element={suspended(<PlansPage />)} />
          <Route path="/records" element={suspended(<RecordsPage />)} />
          <Route path="/scores" element={<Navigate to="/today" replace />} />
          <Route path="/compliance" element={suspended(<CompliancePage />)} />
          {plansNav
            .filter((item) => item.phase === "phase2")
            .map((item) => (
              <Route
                key={item.to}
                path={item.to}
                element={suspended(
                  <PlaceholderPage titleKey={item.labelKey} phase={item.phase} />,
                )}
              />
            ))}
          {blockNav
            // Only screens not built yet get a placeholder; built ones have their own route.
            .filter((item) => item.phase === "phase2")
            .map((item) => (
              <Route
                key={item.segment}
                path={`/blocks/:blockId/${item.segment}`}
                element={suspended(
                  <PlaceholderPage titleKey={item.labelKey} phase={item.phase} />,
                )}
              />
            ))}
          {/* Pivot logs come with P2d; the placeholder is gated on pivots_gensets. */}
          <Route path="/blocks/:blockId/pivot-logs" element={suspended(<PivotLogsPage />)} />
          <Route path="/blocks/:blockId/pivot-costs" element={suspended(<PivotCostsPage />)} />
          <Route path="/pivots/compare" element={suspended(<ComparePivotsPage />)} />
          <Route
            path="/ask"
            element={suspended(<PlaceholderPage titleKey="top.ask" phase="phase2" />)}
          />
          <Route path="/alerts" element={suspended(<AlertsPage />)} />
          <Route path="/settings/workspace" element={suspended(<SettingsWorkspacePage />)} />
          <Route path="/settings/:section" element={suspended(<SettingsSectionPage />)} />
        </Route>
      </Route>
      <Route path="/" element={<Navigate to="/today" replace />} />
      <Route path="*" element={<Navigate to="/today" replace />} />
    </Routes>
  )
}
