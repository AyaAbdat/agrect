import { useQueryClient } from "@tanstack/react-query"
import { useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { NavLink } from "react-router"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { useAuth } from "../../app/auth"
import { FarmLogo, useFarmHead } from "../../app/FarmLogo"
import { settingsNav, settingsPath } from "../../app/navigation"
import { Modal } from "../../components/Modal"
import { canAdd } from "../../lib/access"
import { ApiError, apiSend, apiUpload } from "../../lib/api"
import { crumbClass, navItemClass, sectionLabelClass } from "../../lib/navStyles"
import { LoadError, PageSkeleton, outlineBtn, primaryBtn } from "../weather/ui"

const LOGO_TYPES = ["image/jpeg", "image/png", "image/webp"]
/** Same limit as the API (access/files.py). */
const LOGO_MAX_BYTES = 5 * 1024 * 1024

function errorKey(error: unknown, fallback: string): string {
  if (!(error instanceof ApiError)) return fallback
  switch (error.fields.file) {
    case "image.file_type":
      return "farmLogo.errors.type"
    case "image.file_too_large":
      return "farmLogo.errors.size"
    case "image.file_required":
      return "farmLogo.errors.empty"
  }
  if (error.status === 413) return "farmLogo.errors.size"
  if (error.status === 403) return "farmLogo.errors.forbidden"
  return fallback
}

/** Settings › Farm logo: preview, upload, replace and remove (P6b). */
export function FarmLogoPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { currentFarmId, access } = useAuth()
  const farmQuery = useFarmHead(currentFarmId)
  const farm = farmQuery.data
  const mayEdit = canAdd(access, "farm_settings")
  const fileInput = useRef<HTMLInputElement>(null)
  const [percent, setPercent] = useState<number | null>(null)
  const [removing, setRemoving] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const busy = percent !== null || removing

  async function upload(file: File | undefined) {
    if (file === undefined || busy) return
    setNotice(null)
    setError(null)
    if (!LOGO_TYPES.includes(file.type)) {
      setError("farmLogo.errors.type")
      return
    }
    if (file.size > LOGO_MAX_BYTES) {
      setError("farmLogo.errors.size")
      return
    }
    const form = new FormData()
    form.append("file", file)
    setPercent(0)
    try {
      await apiUpload(`/v1/farms/${currentFarmId}/logo`, form, setPercent, { method: "PUT" })
      await queryClient.invalidateQueries({ queryKey: ["farm", currentFarmId] })
      setNotice("farmLogo.saved")
    } catch (caught) {
      setError(errorKey(caught, "farmLogo.errors.save"))
    } finally {
      setPercent(null)
    }
  }

  async function remove() {
    setNotice(null)
    setError(null)
    setRemoving(true)
    try {
      await apiSend("DELETE", `/v1/farms/${currentFarmId}/logo`)
      await queryClient.invalidateQueries({ queryKey: ["farm", currentFarmId] })
      setNotice("farmLogo.removed")
    } catch (caught) {
      setError(errorKey(caught, "farmLogo.errors.remove"))
    } finally {
      setRemoving(false)
      setConfirming(false)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <header>
        <p className={crumbClass}>{t("settings.crumb")}</p>
        <h1 className="text-[24px] font-bold leading-tight">{t("settings.title")}</h1>
        <p className="mt-1 text-mut">{t("settings.sub")}</p>
      </header>
      <div className="flex items-start gap-5">
        <nav className="w-[260px] shrink-0 rounded-2xl border border-line bg-white p-3">
          {settingsNav.map((group) => (
            <div key={group.labelKey}>
              <p className={sectionLabelClass}>{t(group.labelKey)}</p>
              {group.items.map((item) => (
                <NavLink
                  key={item.id}
                  to={settingsPath(item.id)}
                  end
                  className={({ isActive }) => navItemClass(isActive)}
                >
                  {t(item.labelKey)}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <section className="min-w-0 flex-1">
          {farmQuery.isPending ? <PageSkeleton /> : null}
          {farmQuery.isError ? <LoadError onRetry={() => void farmQuery.refetch()} /> : null}
          {farm !== undefined ? (
            <div className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-5">
              <div>
                <h2 className="text-[16px] font-bold">{t("farmLogo.title")}</h2>
                <p className="mt-1 text-[13px] text-mut">{t("farmLogo.sub")}</p>
              </div>
              <div className="flex flex-wrap items-center gap-4 rounded-xl bg-[#F9FAFB] p-4">
                <FarmLogo farm={farm} large />
                <div className="min-w-0 flex-1">
                  <p className="text-[12px] text-mut">{t("farmLogo.preview")}</p>
                  <p className="truncate text-[18px] font-bold">{farm.name}</p>
                  <p className="text-[12px] text-mut">{t("app.poweredBy")}</p>
                </div>
              </div>
              {farm.has_logo ? null : <p className="text-[13px] text-mut">{t("farmLogo.none")}</p>}
              {mayEdit ? (
                <div className="flex flex-col gap-2">
                  <div className="flex flex-wrap gap-2">
                    <input
                      ref={fileInput}
                      type="file"
                      accept={LOGO_TYPES.join(",")}
                      aria-label={t(farm.has_logo ? "farmLogo.replace" : "farmLogo.upload")}
                      className="hidden"
                      onChange={(event) => {
                        const file = event.target.files?.[0]
                        event.target.value = ""
                        void upload(file)
                      }}
                    />
                    <Button
                      type="button"
                      className={cn(primaryBtn, "h-11")}
                      disabled={busy}
                      onClick={() => fileInput.current?.click()}
                    >
                      {percent !== null
                        ? t("farmLogo.uploading", { percent })
                        : t(farm.has_logo ? "farmLogo.replace" : "farmLogo.upload")}
                    </Button>
                    {farm.has_logo ? (
                      <button
                        type="button"
                        className={cn(outlineBtn, "h-11 text-red disabled:opacity-50")}
                        disabled={busy}
                        onClick={() => setConfirming(true)}
                      >
                        {t("farmLogo.remove")}
                      </button>
                    ) : null}
                  </div>
                  <p className="text-[12px] text-mut">{t("farmLogo.formats")}</p>
                </div>
              ) : (
                <p className="text-[13px] text-mut">{t("farmLogo.viewOnly")}</p>
              )}
              {notice !== null ? (
                <p role="status" className="rounded-xl bg-mint px-4 py-3 text-[13px] font-medium text-pri">
                  {t(notice)}
                </p>
              ) : null}
              {error !== null ? (
                <p role="alert" className="rounded-xl bg-[#FEE2E2] px-4 py-3 text-[13px] font-medium text-red">
                  {t(error)}
                </p>
              ) : null}
            </div>
          ) : null}
        </section>
      </div>
      <Modal
        open={confirming}
        onClose={() => setConfirming(false)}
        title={t("farmLogo.removeTitle")}
        labelledBy="remove-logo-title"
        footer={
          <>
            <button type="button" className={cn(outlineBtn, "h-11")} onClick={() => setConfirming(false)}>
              {t("farmLogo.cancel")}
            </button>
            <Button
              type="button"
              className="h-11 rounded-full bg-red px-4 text-[13px] font-semibold text-white"
              disabled={removing}
              onClick={() => void remove()}
            >
              {t("farmLogo.remove")}
            </Button>
          </>
        }
      >
        <p className="text-[13px]">{t("farmLogo.removeText")}</p>
      </Modal>
    </div>
  )
}
