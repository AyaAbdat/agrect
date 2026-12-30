import "./lib/zodSetup"
import "@fontsource/inter/400.css"
import "@fontsource/inter/500.css"
import "@fontsource/inter/600.css"
import "@fontsource/inter/700.css"
import "@fontsource/noto-sans-arabic/400.css"
import "@fontsource/noto-sans-arabic/500.css"
import "@fontsource/noto-sans-arabic/600.css"
import "@fontsource/noto-sans-arabic/700.css"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { registerSW } from "virtual:pwa-register"
import { startOutbox } from "./lib/outbox"
import { App } from "./App"
import { Providers } from "./app/providers"
import "./i18n"
import "./index.css"

// A new deploy replaces the saved copy and reloads the page (no stale screens after updates).
const CHECK_EVERY_MS = 30 * 60 * 1000
registerSW({
  immediate: true,
  onRegisteredSW(_url, registration) {
    if (registration === undefined) return
    const check = () => {
      if (navigator.onLine) void registration.update()
    }
    setInterval(check, CHECK_EVERY_MS)
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") check()
    })
  },
})

startOutbox()

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Providers>
      <App />
    </Providers>
  </StrictMode>,
)
