import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { apiFetchBlob } from "../../lib/api"
import type { CaptureKind } from "./types"

type MediaState =
  | { status: "loading"; url: null }
  | { status: "ready"; url: string }
  | { status: "error"; url: null }

export function CaptureMedia({
  farmId,
  captureId,
  kind,
  alt,
}: {
  farmId: string
  captureId: string
  kind: CaptureKind
  alt: string
}) {
  const { t } = useTranslation()
  const [state, setState] = useState<MediaState>({ status: "loading", url: null })

  useEffect(() => {
    if (kind === "text") return
    const controller = new AbortController()
    let objectUrl: string | null = null
    setState({ status: "loading", url: null })

    void apiFetchBlob(`/v1/farms/${farmId}/captures/${captureId}/file`, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return
        objectUrl = URL.createObjectURL(blob)
        setState({ status: "ready", url: objectUrl })
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return
        setState({ status: "error", url: null })
      })

    return () => {
      controller.abort()
      if (objectUrl !== null) {
        URL.revokeObjectURL(objectUrl)
      }
    }
  }, [farmId, captureId, kind])

  if (kind === "text") return null

  if (state.status === "loading") {
    return kind === "photo" ? (
      <div
        className="h-20 w-24 animate-pulse rounded-xl border border-line bg-[#F3F5F3]"
        aria-label={t("common.loading")}
      />
    ) : (
      <div
        className="h-9 w-56 animate-pulse rounded-full bg-[#F3F5F3]"
        aria-label={t("common.loading")}
      />
    )
  }

  if (state.status === "error") {
    return <p className="text-[12px] text-mut">{t("captures.mediaError")}</p>
  }

  if (kind === "photo") {
    return (
      <a
        href={state.url}
        target="_blank"
        rel="noreferrer"
        className="inline-block overflow-hidden rounded-xl border border-line"
      >
        <img
          src={state.url}
          alt={alt}
          className="h-20 w-24 object-cover"
        />
      </a>
    )
  }

  return (
    <audio
      controls
      preload="metadata"
      src={state.url}
      className="h-9 max-w-[280px]"
    />
  )
}
