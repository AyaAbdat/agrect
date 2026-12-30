import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import type { ReactNode } from "react"
import { I18nextProvider } from "react-i18next"
import { BrowserRouter } from "react-router"
import { i18n } from "../i18n"
import { onOutboxDelivered } from "../lib/outbox"
import { AuthProvider } from "./auth"

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

// An entry kept offline was just sent: refetch whatever is on screen (journal, alerts…).
onOutboxDelivered(() => void queryClient.invalidateQueries())

export function Providers({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <I18nextProvider i18n={i18n}>
        <BrowserRouter>
          <AuthProvider>{children}</AuthProvider>
        </BrowserRouter>
      </I18nextProvider>
    </QueryClientProvider>
  )
}
