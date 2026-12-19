import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createContext, useCallback, useContext, useLayoutEffect, useState } from "react"
import type { ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Navigate, Outlet, useLocation, useNavigate } from "react-router"
import { Button } from "@/components/ui/button"
import { ApiError, apiGet, apiSend, setUnauthorizedHandler } from "../lib/api"
import { clearToken, getToken, setToken } from "../lib/auth"
import { FULL_ACCESS, type FarmAccess } from "../lib/access"

import type { MeProfile } from "../features/settings/types"

type Me = MeProfile

type TokenResponse = {
  access_token: string
}

type AuthContextValue = {
  user: Me | null
  currentFarmId: string | null
  /** The signed-in person's access on the current farm; full for the owner. */
  access: FarmAccess
  isAdmin: boolean
  chooseFarm: (farmId: string | null) => void
  /** Store a token from an invite or password reset and load the account. */
  signInWithToken: (token: string) => Promise<void>
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  sessionPending: boolean
  meError: unknown
  refetchMe: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)
const FARM_KEY = "agrect.farm"

function storedFarm(): string | null {
  try {
    return localStorage.getItem(FARM_KEY)
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [hasToken, setHasToken] = useState(() => getToken() !== null)
  const [farmChoice, setFarmChoice] = useState<string | null>(storedFarm)

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => apiGet<Me>("/v1/me"),
    enabled: hasToken,
  })

  useLayoutEffect(() => {
    setUnauthorizedHandler(() => {
      setHasToken(false)
      void navigate("/login", { replace: true })
    })
  }, [navigate])

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await apiSend<TokenResponse>("POST", "/v1/auth/login", {
        email,
        password,
      })
      setToken(result.access_token)
      setHasToken(true)
      await queryClient.invalidateQueries({ queryKey: ["me"] })
    },
    [queryClient],
  )

  const signInWithToken = useCallback(
    async (token: string) => {
      setToken(token)
      setHasToken(true)
      await queryClient.invalidateQueries({ queryKey: ["me"] })
    },
    [queryClient],
  )

  const chooseFarm = useCallback(
    (farmId: string | null) => {
      try {
        if (farmId === null) localStorage.removeItem(FARM_KEY)
        else localStorage.setItem(FARM_KEY, farmId)
      } catch {
        // storage can be unavailable (private mode): the choice lasts for this tab only
      }
      setFarmChoice(farmId)
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" })
    },
    [queryClient],
  )

  const logout = useCallback(() => {
    try {
      localStorage.removeItem(FARM_KEY)
    } catch {
      // ignore
    }
    setFarmChoice(null)
    clearToken()
    setHasToken(false)
    queryClient.clear()
    // Saved API answers belong to this account; drop them on logout (D-122).
    if ("caches" in window) void caches.delete("agrect-api")
    void navigate("/login", { replace: true })
  }, [navigate, queryClient])

  const user = meQuery.data ?? null
  const isAdmin = user?.role === "admin"
  // Admin: the farm opened from the clients list (any farm). Others: one of their farms.
  const currentFarmId =
    user === null
      ? null
      : isAdmin
        ? farmChoice
        : (user.farms.find((farm) => farm.id === farmChoice)?.id ?? user.farms[0]?.id ?? null)
  const accessQuery = useQuery({
    queryKey: ["access", currentFarmId],
    queryFn: () => apiGet<FarmAccess>(`/v1/farms/${currentFarmId}/access`),
    enabled: currentFarmId !== null,
    staleTime: 60 * 1000,
  })
  const value: AuthContextValue = {
    user,
    currentFarmId,
    access:
      accessQuery.data ??
      (user?.farms.find((farm) => farm.id === currentFarmId)?.access === "owner"
        ? FULL_ACCESS
        : { ...FULL_ACCESS, kind: isAdmin ? "admin" : "member", parts: isAdmin ? FULL_ACCESS.parts : [], can_add: false, actions: [], money: isAdmin ? FULL_ACCESS.money : [], read_only: isAdmin }),
    isAdmin,
    chooseFarm,
    signInWithToken,
    login,
    logout,
    sessionPending: hasToken && meQuery.isPending,
    meError: meQuery.error,
    refetchMe: async () => {
      await meQuery.refetch()
    },
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (value === null) {
    throw new Error("useAuth must be used within AuthProvider")
  }
  return value
}

function Spinner() {
  return (
    <span
      className="size-5 shrink-0 animate-spin rounded-full border-2 border-line border-t-pri"
      aria-hidden="true"
    />
  )
}

export function RequireAuth() {
  const { t } = useTranslation()
  const location = useLocation()
  const { user, sessionPending, meError, refetchMe, isAdmin, currentFarmId } = useAuth()

  if (getToken() === null) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }
  if (sessionPending) {
    return (
      <div className="flex h-screen items-center justify-center gap-3 bg-bg text-text">
        <Spinner />
        <p>{t("common.loading")}</p>
      </div>
    )
  }
  if (meError) {
    if (meError instanceof ApiError && meError.status === 401) {
      return <Navigate to="/login" replace state={{ from: location }} />
    }
    return (
      <div className="flex h-screen flex-col items-center justify-center gap-3 bg-bg px-6 text-center text-text">
        <p>{t("common.loadError")}</p>
        <Button type="button" onClick={() => void refetchMe()}>
          {t("common.retry")}
        </Button>
      </div>
    )
  }
  if (isAdmin && currentFarmId === null) {
    return <Navigate to="/admin" replace />
  }
  if (!isAdmin && user !== null && user.farms.length > 0 && user.farms.every((farm) => farm.suspended)) {
    return (
      <div className="flex h-screen items-center justify-center bg-bg px-6 text-center text-text">
        <p>{t("auth.suspended")}</p>
      </div>
    )
  }
  if (user === null || (!isAdmin && user.farms.length === 0)) {
    return (
      <div className="flex h-screen items-center justify-center bg-bg px-6 text-center text-text">
        <p>{t("auth.noFarm")}</p>
      </div>
    )
  }
  return <Outlet />
}
