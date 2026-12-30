import { useParams } from "react-router"
import { settingsTitleKey } from "../app/navigation"
import { PlaceholderPage } from "../components/PlaceholderPage"
import { AlertSettingsPage } from "../features/alerts/AlertSettingsPage"
import { InventoriesPage } from "../features/inventories/InventoriesPage"
import { FarmBorderPage } from "../features/settings/FarmBorderPage"
import { FarmDetailsPage } from "../features/settings/FarmDetailsPage"
import { FarmLogoPage } from "../features/settings/FarmLogoPage"
import { ProfilePage } from "../features/settings/ProfilePage"
import { UnitsPage } from "../features/settings/UnitsPage"
import { SeasonStartsPage } from "../features/seasons/SeasonStartsPage"

export function SettingsSectionPage() {
  const { section } = useParams()
  if (section === "profile") return <ProfilePage />
  if (section === "units") return <UnitsPage />
  if (section === "inventories") return <InventoriesPage />
  if (section === "farm-details") return <FarmDetailsPage />
  if (section === "farm-logo") return <FarmLogoPage />
  if (section === "farm-border") return <FarmBorderPage />
  if (section === "alerts") return <AlertSettingsPage />
  if (section === "seasons") return <SeasonStartsPage />
  return <PlaceholderPage titleKey={settingsTitleKey(section)} phase="phase2" />
}
