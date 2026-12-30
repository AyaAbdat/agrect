import { useQueryClient } from "@tanstack/react-query"
import { Mic, Square, Trash2 } from "lucide-react"
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type DragEvent,
  type FormEvent,
} from "react"
import { useTranslation } from "react-i18next"
import { Drawer } from "../../components/Drawer"
import { apiSend } from "../../lib/api"
import type { BlockListItem } from "../blocks/types"
import { usePivot } from "../pivots/api"
import { useAuth } from "../../app/auth"
import {
  ChoiceChip,
  FieldError,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import { CapturePlace } from "./CapturePlace"
import { captureErrorState } from "./errors"
import { LocationField } from "./LocationField"
import { pointOf, type CapturePoint } from "./location"
import {
  CAPTURE_CATEGORIES,
  captureCategoryKey,
  type CaptureCategory,
  type CaptureItem,
  type CaptureKind,
} from "./types"
import { sendOrKeep } from "../../lib/outbox"

const FORM_ID = "quick-capture-form"
const MAX_VOICE_SECONDS = 120
const VOICE_MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
  "audio/ogg",
]

function formatTimer(totalSeconds: number): string {
  const clamped = Math.max(0, Math.min(MAX_VOICE_SECONDS, Math.floor(totalSeconds)))
  const minutes = Math.floor(clamped / 60)
  const seconds = clamped % 60
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
}

function voiceExtension(mimeType: string): string {
  if (mimeType.includes("mp4") || mimeType.includes("m4a")) return "m4a"
  if (mimeType.includes("ogg")) return "ogg"
  return "webm"
}

function pickVoiceMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined
  if (typeof MediaRecorder.isTypeSupported !== "function") return undefined
  return VOICE_MIME_CANDIDATES.find((candidate) => MediaRecorder.isTypeSupported(candidate))
}

function hasVoiceSupport(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof MediaRecorder !== "undefined" &&
    typeof navigator !== "undefined" &&
    navigator.mediaDevices !== undefined &&
    typeof navigator.mediaDevices.getUserMedia === "function"
  )
}

export function QuickCaptureDrawer({
  open,
  onOpenChange,
  farmId,
  blocks,
  defaultBlockId,
  capture = null,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  farmId: string | null
  blocks: BlockListItem[]
  defaultBlockId: string | null
  capture?: CaptureItem | null
  onSaved?: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const isEdit = capture !== null

  const [kind, setKind] = useState<CaptureKind>("photo")
  const [photoFile, setPhotoFile] = useState<File | null>(null)
  const [photoPreviewUrl, setPhotoPreviewUrl] = useState<string | null>(null)
  const [dragActive, setDragActive] = useState(false)

  const [voiceFile, setVoiceFile] = useState<File | null>(null)
  const [voicePreviewUrl, setVoicePreviewUrl] = useState<string | null>(null)
  const [recording, setRecording] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [recordedSec, setRecordedSec] = useState(0)
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null)

  const [caption, setCaption] = useState("")
  const [blockId, setBlockId] = useState("")
  const [row, setRow] = useState("")
  const [position, setPosition] = useState("")
  const [category, setCategory] = useState<CaptureCategory | null>(null)
  const [point, setPoint] = useState<CapturePoint | null>(null)
  const [locating, setLocating] = useState(false)
  const { access } = useAuth()
  const chosenBlock = blocks.find((block) => block.id === blockId)
  // D-128: "Genset problem" only on a pivot block whose pivot has a genset linked.
  const pivotQuery = usePivot(chosenBlock?.id, chosenBlock?.irrigation_kind === "pivot" && access.parts.includes("pivots_gensets"))
  const hasGenset = pivotQuery.data !== undefined && pivotQuery.data !== null && pivotQuery.data.genset_machine_id !== null

  const [submitting, setSubmitting] = useState(false)
  const [uploadPct, setUploadPct] = useState<number | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const timerRef = useRef<number | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const elapsedRef = useRef(0)

  const stopTracks = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    if (streamRef.current !== null) {
      for (const track of streamRef.current.getTracks()) {
        track.stop()
      }
      streamRef.current = null
    }
  }, [])

  const abortRecording = useCallback(() => {
    const recorder = recorderRef.current
    recorderRef.current = null
    if (recorder !== null && recorder.state !== "inactive") {
      recorder.onstop = null
      recorder.ondataavailable = null
      try {
        recorder.stop()
      } catch {
        // Ignore already-stopped recorder.
      }
    }
    chunksRef.current = []
    stopTracks()
    setRecording(false)
  }, [stopTracks])

  useEffect(() => {
    if (photoFile === null) {
      setPhotoPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(photoFile)
    setPhotoPreviewUrl(url)
    return () => {
      URL.revokeObjectURL(url)
    }
  }, [photoFile])

  useEffect(() => {
    if (voiceFile === null) {
      setVoicePreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(voiceFile)
    setVoicePreviewUrl(url)
    return () => {
      URL.revokeObjectURL(url)
    }
  }, [voiceFile])

  useEffect(() => {
    if (!open) {
      abortRecording()
      return
    }
    setFormError(null)
    setFieldErrors({})
    setUploadPct(null)
    setVoiceNotice(null)
    setDragActive(false)
    setPhotoFile(null)
    setVoiceFile(null)
    setElapsedSec(0)
    setRecordedSec(0)
    elapsedRef.current = 0
    setPoint(null)
    if (capture !== null) {
      setKind(capture.kind)
      setCaption(capture.caption ?? "")
      setBlockId(capture.block_id ?? "")
      setRow(capture.row ?? "")
      setPosition(capture.position ?? "")
      setCategory(capture.category)
    } else {
      setKind("photo")
      setCaption("")
      setBlockId(defaultBlockId ?? "")
      setRow("")
      setPosition("")
      setCategory(null)
    }
  }, [open, capture, defaultBlockId, abortRecording])

  useEffect(() => {
    return () => {
      abortRecording()
    }
  }, [abortRecording])

  function handleTabChange(next: CaptureKind) {
    if (next === kind) return
    if (recording) abortRecording()
    setKind(next)
    setFormError(null)
    setFieldErrors((prev) => {
      const nextErrors = { ...prev }
      delete nextErrors.file
      delete nextErrors.caption
      return nextErrors
    })
  }

  function handlePhotoSelected(file: File | null) {
    setPhotoFile(file)
    setFieldErrors((prev) => {
      if (prev.file === undefined) return prev
      const next = { ...prev }
      delete next.file
      return next
    })
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragActive(false)
    const dropped = event.dataTransfer.files[0] ?? null
    if (dropped !== null) {
      handlePhotoSelected(dropped)
    }
  }

  function stopRecording() {
    const recorder = recorderRef.current
    if (recorder !== null && recorder.state !== "inactive") {
      recorder.stop()
    } else {
      stopTracks()
      setRecording(false)
    }
  }

  async function startRecording() {
    setVoiceNotice(null)
    setFieldErrors((prev) => {
      if (prev.file === undefined) return prev
      const next = { ...prev }
      delete next.file
      return next
    })

    if (!hasVoiceSupport()) {
      setVoiceNotice("captures.voice.unsupported")
      return
    }

    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (error: unknown) {
      if (
        error instanceof DOMException &&
        (error.name === "NotFoundError" || error.name === "DevicesNotFoundError")
      ) {
        setVoiceNotice("captures.voice.noMicrophone")
      } else {
        setVoiceNotice("captures.voice.permissionDenied")
      }
      return
    }

    const mimeType = pickVoiceMimeType()
    let recorder: MediaRecorder
    try {
      recorder =
        mimeType !== undefined
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream)
    } catch {
      for (const track of stream.getTracks()) track.stop()
      setVoiceNotice("captures.voice.unsupported")
      return
    }

    streamRef.current = stream
    recorderRef.current = recorder
    chunksRef.current = []
    elapsedRef.current = 0
    setVoiceFile(null)
    setElapsedSec(0)
    setRecordedSec(0)
    setRecording(true)

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data.size > 0) {
        chunksRef.current.push(event.data)
      }
    }

    recorder.onstop = () => {
      const finalMime = recorder.mimeType || mimeType || "audio/webm"
      const blob = new Blob(chunksRef.current, { type: finalMime })
      chunksRef.current = []
      recorderRef.current = null
      stopTracks()
      setRecording(false)
      if (blob.size > 0) {
        const ext = voiceExtension(finalMime)
        const file = new File([blob], `voice-capture.${ext}`, { type: finalMime })
        setVoiceFile(file)
        setRecordedSec(Math.max(1, elapsedRef.current))
      }
    }

    recorder.start()
    timerRef.current = window.setInterval(() => {
      elapsedRef.current += 1
      setElapsedSec(elapsedRef.current)
      if (elapsedRef.current >= MAX_VOICE_SECONDS) {
        if (recorder.state !== "inactive") {
          recorder.stop()
        }
      }
    }, 1000)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (farmId === null || submitting || recording || locating) return

    const nextFields: Record<string, string> = {}
    const trimmedCaption = caption.trim()
    const effectiveKind = isEdit ? capture.kind : kind

    if (!isEdit) {
      if (effectiveKind === "photo" && photoFile === null) {
        nextFields.file = "captures.errors.fileRequired"
      }
      if (effectiveKind === "voice" && voiceFile === null) {
        nextFields.file = "captures.errors.fileRequired"
      }
    }
    if (effectiveKind === "text" && trimmedCaption === "") {
      nextFields.caption = "captures.errors.textRequired"
    }
    if (category === null) {
      nextFields.category = "captures.errors.categoryRequired"
    }

    if (Object.keys(nextFields).length > 0) {
      setFieldErrors(nextFields)
      setFormError(null)
      return
    }

    setSubmitting(true)
    setFormError(null)
    setFieldErrors({})

    try {
      if (isEdit) {
        await apiSend<CaptureItem>(
          "PATCH",
          `/v1/farms/${farmId}/captures/${capture.id}`,
          {
            caption: trimmedCaption === "" ? null : trimmedCaption,
            category,
            block_id: blockId === "" ? null : blockId,
            row: row.trim() === "" ? null : row.trim(),
            position: position.trim() === "" ? null : position.trim(),
          },
          { "If-Match": String(capture.version) },
        )
      } else {
        const parts: { name: string; value: string | Blob; filename?: string }[] = [
          { name: "kind", value: effectiveKind },
          { name: "category", value: category as CaptureCategory },
        ]
        if (blockId !== "") parts.push({ name: "block_id", value: blockId })
        if (row.trim() !== "") parts.push({ name: "row", value: row.trim() })
        if (position.trim() !== "") parts.push({ name: "position", value: position.trim() })
        if (point !== null) {
          parts.push({ name: "lat", value: point.lat }, { name: "lon", value: point.lon })
          if (point.accuracy_m !== null) parts.push({ name: "accuracy_m", value: point.accuracy_m })
        }
        if (trimmedCaption !== "") parts.push({ name: "caption", value: trimmedCaption })
        if (effectiveKind === "photo" && photoFile !== null) {
          parts.push({ name: "file", value: photoFile, filename: photoFile.name })
        } else if (effectiveKind === "voice" && voiceFile !== null) {
          parts.push({ name: "file", value: voiceFile, filename: voiceFile.name })
        }
        const result = await sendOrKeep<CaptureItem>({
          method: "POST",
          url: `/v1/farms/${farmId}/captures`,
          form: parts,
          label: `${t("captures.title")}${trimmedCaption !== "" ? ` · ${trimmedCaption.slice(0, 40)}` : ""}`,
        })
        if (result.queued) {
          onOpenChange(false)
          return
        }
      }

      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["journal"] }),
        queryClient.invalidateQueries({ queryKey: ["captures", farmId] }),
        queryClient.invalidateQueries({ queryKey: ["operations", farmId] }),
        queryClient.invalidateQueries({ queryKey: ["alerts", farmId] }),
      ])
      onSaved?.()
      onOpenChange(false)
    } catch (error: unknown) {
      const state = captureErrorState(error)
      setFormError(state.form)
      setFieldErrors(state.fields)
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["journal"] })
        await queryClient.invalidateQueries({ queryKey: ["captures", farmId] })
      }
    } finally {
      setSubmitting(false)
      setUploadPct(null)
    }
  }

  const effectiveKind = isEdit ? capture.kind : kind
  const savedPoint = pointOf(capture)
  const voiceSupported = hasVoiceSupport()

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      crumb={t("captures.crumb")}
      title={isEdit ? t("captures.editTitle") : t("captures.title")}
      sub={isEdit ? undefined : t("captures.sub")}
      footer={
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            className={outlineBtn}
            disabled={submitting}
            onClick={() => onOpenChange(false)}
          >
            {t("captures.cancel")}
          </button>
          <button
            type="submit"
            form={FORM_ID}
            className={primaryBtn}
            disabled={submitting || recording || locating || farmId === null}
          >
            {submitting
              ? isEdit
                ? t("captures.saving")
                : t("captures.uploading")
              : isEdit
                ? t("captures.saveChanges")
                : t("captures.saveToJournal")}
          </button>
        </div>
      }
    >
      <form id={FORM_ID} onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4">
        {formError !== null ? (
          <div
            role="alert"
            className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
          >
            {t(formError)}
          </div>
        ) : null}

        {!isEdit ? (
          <div className="flex flex-wrap gap-2" role="tablist" aria-label={t("captures.kindLabel")}>
            {(["photo", "voice", "text"] as CaptureKind[]).map((tabKind) => (
              <button
                key={tabKind}
                type="button"
                role="tab"
                aria-selected={kind === tabKind}
                onClick={() => handleTabChange(tabKind)}
                className={`inline-flex h-8 items-center rounded-full px-3.5 text-[12px] font-semibold transition-colors ${
                  kind === tabKind
                    ? "bg-pri text-white"
                    : "border border-line bg-white text-text hover:bg-[#F9FAFB]"
                }`}
              >
                {t(`captures.tabs.${tabKind}`)}
              </button>
            ))}
          </div>
        ) : null}

        {!isEdit && kind === "photo" ? (
          <div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => {
                const chosen = e.target.files?.[0] ?? null
                handlePhotoSelected(chosen)
                e.target.value = ""
              }}
            />
            {photoFile !== null && photoPreviewUrl !== null ? (
              <div className="flex flex-col gap-2 rounded-2xl border border-line bg-[#F9FAFB] p-3">
                <img
                  src={photoPreviewUrl}
                  alt={photoFile.name}
                  className="max-h-52 w-full rounded-xl object-contain"
                />
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate text-[12px] text-mut">{photoFile.name}</span>
                  <button
                    type="button"
                    className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border border-line bg-white px-3 text-[12px] font-semibold text-text"
                    onClick={() => handlePhotoSelected(null)}
                  >
                    <Trash2 className="size-3.5" aria-hidden="true" />
                    {t("captures.photo.remove")}
                  </button>
                </div>
              </div>
            ) : (
              <div
                role="button"
                tabIndex={0}
                onClick={() => fileInputRef.current?.click()}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault()
                    fileInputRef.current?.click()
                  }
                }}
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragActive(true)
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border px-5 py-9 text-center transition-colors ${
                  dragActive
                    ? "border-pri bg-mint/40"
                    : "border-[#C7D2C9] bg-white hover:bg-[#F9FAFB]"
                }`}
              >
                <p className="text-[13px] font-semibold text-text">
                  {t("captures.photo.dropTitle")}
                </p>
                <p className="mt-1 text-[12px] text-mut">{t("captures.photo.dropSub")}</p>
              </div>
            )}
            <FieldError message={fieldErrors.file} />
          </div>
        ) : null}

        {!isEdit && kind === "voice" ? (
          <div>
            {!voiceSupported ? (
              <div className="rounded-2xl border border-line bg-[#F9FAFB] px-4 py-5 text-center text-[12px] text-mut">
                {t("captures.voice.unsupported")}
              </div>
            ) : (
              <div className="flex flex-col gap-3 rounded-2xl border border-[#C7D2C9] bg-white p-4">
                {voiceNotice !== null ? (
                  <p role="alert" className="rounded-xl bg-[#FEF2F2] px-3 py-2 text-[12px] text-red">
                    {t(voiceNotice)}
                  </p>
                ) : null}

                {recording ? (
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span
                        className="size-2.5 animate-pulse rounded-full bg-red"
                        aria-hidden="true"
                      />
                      <span className="text-[13px] font-semibold text-text">
                        {t("captures.voice.recording")}
                      </span>
                      <span className="text-[12px] font-medium text-mut" dir="ltr">
                        {formatTimer(elapsedSec)} / {formatTimer(MAX_VOICE_SECONDS)}
                      </span>
                    </div>
                    <button
                      type="button"
                      className="inline-flex h-8 items-center gap-1.5 rounded-full bg-red px-3.5 text-[12px] font-semibold text-white"
                      onClick={stopRecording}
                    >
                      <Square className="size-3.5" aria-hidden="true" />
                      {t("captures.voice.stop")}
                    </button>
                  </div>
                ) : voiceFile !== null && voicePreviewUrl !== null ? (
                  <div className="flex flex-col gap-2.5">
                    <audio controls src={voicePreviewUrl} className="w-full" />
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12px] text-mut" dir="ltr">
                        {formatTimer(recordedSec)}
                      </span>
                      <button
                        type="button"
                        className="inline-flex h-8 items-center gap-1.5 rounded-full border border-line bg-white px-3 text-[12px] font-semibold text-text"
                        onClick={() => {
                          setVoiceFile(null)
                          setRecordedSec(0)
                        }}
                      >
                        <Trash2 className="size-3.5" aria-hidden="true" />
                        {t("captures.voice.remove")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-col items-center gap-2 py-3 text-center">
                    <button
                      type="button"
                      className={`${primaryBtn} inline-flex items-center gap-2`}
                      onClick={() => void startRecording()}
                    >
                      <Mic className="size-4" aria-hidden="true" />
                      {t("captures.voice.record")}
                    </button>
                    <p className="text-[12px] text-mut" dir="ltr">
                      {t("captures.voice.maxDuration", { max: formatTimer(MAX_VOICE_SECONDS) })}
                    </p>
                  </div>
                )}
              </div>
            )}
            <FieldError message={fieldErrors.file} />
          </div>
        ) : null}

        {effectiveKind === "text" ? (
          <label className="block">
            <span className="mb-1.5 flex items-center gap-2">
              <span className="text-[13px] font-semibold">{t("captures.text.label")}</span>
              <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">
                {t("weather.required")}
              </span>
            </span>
            <textarea
              rows={4}
              value={caption}
              onChange={(e) => {
                setCaption(e.target.value)
                setFieldErrors((prev) => {
                  if (prev.caption === undefined) return prev
                  const next = { ...prev }
                  delete next.caption
                  return next
                })
              }}
              placeholder={t("captures.text.placeholder")}
              className="w-full rounded-[10px] border border-[#C7D2C9] bg-white px-3 py-2.5 text-[13px] outline-none focus:ring-2 focus:ring-mint"
            />
            <FieldError message={fieldErrors.caption} />
          </label>
        ) : (
          <label className="block">
            <span className="mb-1.5 flex items-center gap-2">
              <span className="text-[13px] font-semibold">{t("captures.captionLabel")}</span>
              <span className="rounded-full bg-[#E5E7EB] px-2 py-0.5 text-[12px] font-semibold text-mut">
                {t("weather.optional")}
              </span>
            </span>
            <input
              type="text"
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              placeholder={t("captures.captionPlaceholder")}
              className={fieldClass}
            />
            <FieldError message={fieldErrors.caption} />
          </label>
        )}

        <div className="grid grid-cols-[1.2fr_1fr_1fr] gap-2.5">
          <label className="block min-w-0">
            <span className="mb-1.5 block text-[13px] font-semibold">
              {t("captures.blockLabel")}
            </span>
            <select
              value={blockId}
              onChange={(e) => setBlockId(e.target.value)}
              className={fieldClass}
            >
              <option value="">{t("captures.blockChoose")}</option>
              {blocks.map((block) => (
                <option key={block.id} value={block.id}>
                  {block.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block min-w-0">
            <span className="mb-1.5 block text-[13px] font-semibold">
              {t("captures.rowLabel")}
            </span>
            <input
              type="text"
              value={row}
              onChange={(e) => setRow(e.target.value)}
              placeholder={t("common.missing")}
              className={fieldClass}
            />
          </label>

          <label className="block min-w-0">
            <span className="mb-1.5 block text-[13px] font-semibold">
              {t("captures.positionLabel")}
            </span>
            <input
              type="text"
              value={position}
              onChange={(e) => setPosition(e.target.value)}
              placeholder={t("common.missing")}
              className={fieldClass}
            />
          </label>
        </div>

        {open && !isEdit ? (
          <LocationField
            point={point}
            onChange={setPoint}
            locating={locating}
            onLocating={setLocating}
            blocks={blocks}
            blockId={blockId === "" ? null : blockId}
            error={fieldErrors.lat ?? fieldErrors.lon ?? fieldErrors.accuracy_m}
          />
        ) : null}
        {isEdit && savedPoint !== null ? (
          <div>
            <span className="text-[13px] font-semibold">{t("captures.location.label")}</span>
            <CapturePlace point={savedPoint} blocks={blocks} />
          </div>
        ) : null}

        <div>
          <span className="mb-2 block text-[13px] font-semibold">
            {t("captures.categoryLabel")}
          </span>
          <div className="flex flex-wrap gap-2">
            {[...CAPTURE_CATEGORIES, ...(hasGenset || category === "genset_problem" ? (["genset_problem"] as const) : [])].map((cat) => (
              <ChoiceChip
                key={cat}
                selected={category === cat}
                onClick={() => {
                  setCategory(cat)
                  setFieldErrors((prev) => {
                    if (prev.category === undefined) return prev
                    const next = { ...prev }
                    delete next.category
                    return next
                  })
                }}
              >
                {t(captureCategoryKey(cat))}
              </ChoiceChip>
            ))}
          </div>
          <FieldError message={fieldErrors.category} />
        </div>

        {!isEdit ? (
          <p className="text-[12px] text-mut">{t("captures.reviewNote")}</p>
        ) : null}

        {submitting && uploadPct !== null ? (
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between text-[12px] text-mut">
              <span>{t("captures.uploading")}</span>
              <span dir="ltr">{uploadPct}%</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#E5E7EB]">
              <div
                className="h-full rounded-full bg-pri transition-all"
                style={{ width: `${uploadPct}%` }}
              />
            </div>
          </div>
        ) : null}
      </form>
    </Drawer>
  )
}
