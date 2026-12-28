import { Copy, Download, Mail, Printer, Share2 } from "lucide-react"
import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router"
import { ApiError, apiSend } from "../../lib/api"
import { useAuth } from "../../app/auth"
import { FormError, inputClass, outlineButton, primaryButton } from "../pivots/ui"
import { exportErrorKey } from "./errors"
import { WITH_AMOUNTS, printPath, type ExportLink, type ExportRequest } from "./types"

/** `blob` is null for a PDF: the browser makes it from the printable page. */
export type MadeFile = { name: string; blob: Blob | null }

function split(name: string): [string, string] {
  const dot = name.lastIndexOf(".")
  return dot < 0 ? [name, ""] : [name.slice(0, dot), name.slice(dot)]
}

function save(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

function EmailForm({
  path,
  body,
  fileName,
}: {
  path: string
  body: ExportRequest & { include_amounts: boolean }
  fileName: string
}) {
  const { t } = useTranslation()
  const [to, setTo] = useState("")
  const [subject, setSubject] = useState(split(fileName)[0].replaceAll("_", " "))
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle")
  // Another choice of amounts makes another file: it can be sent again.
  const [sentWith, setSentWith] = useState(body.include_amounts)
  const sent = state === "sent" && sentWith === body.include_amounts
  const [error, setError] = useState<string | null>(null)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setState("sending")
    try {
      const { sent: accepted } = await apiSend<{ sent: boolean }>("POST", `${path}/email`, {
        ...body,
        email_to: to.trim(),
        subject,
      })
      setSentWith(body.include_amounts)
      setState(accepted ? "sent" : "idle")
      if (!accepted) setError("exports.errors.notSent")
    } catch (caught) {
      setState("idle")
      setError(exportErrorKey(caught instanceof ApiError ? caught : null))
    }
  }

  return (
    <form className="flex flex-col gap-3 rounded-xl border border-line p-3" onSubmit={(event) => void onSubmit(event)}>
      <label className="block">
        <span className="mb-1 block text-[13px] font-semibold">{t("exports.emailTo")}</span>
        <input
          type="email"
          dir="ltr"
          autoComplete="email"
          required
          className={inputClass}
          value={to}
          onChange={(change) => {
            setTo(change.target.value)
            setState("idle")
          }}
        />
      </label>
      <label className="block">
        <span className="mb-1 block text-[13px] font-semibold">{t("exports.subject")}</span>
        <input
          className={inputClass}
          dir="auto"
          required
          maxLength={200}
          value={subject}
          onChange={(change) => setSubject(change.target.value)}
        />
      </label>
      {error !== null ? <FormError message={error} /> : null}
      {sent ? (
        <p role="status" className="text-[13px] font-semibold text-pri">
          {t("exports.sent")}
        </p>
      ) : null}
      <button type="submit" className={primaryButton} disabled={state === "sending" || sent}>
        {state === "sending" ? t("exports.sending") : t("exports.send")}
      </button>
    </form>
  )
}

/** The finished file: its name (can be changed), then share, download, link or email. */
export function ExportResult({
  farmId,
  request,
  file,
}: {
  farmId: string
  request: ExportRequest
  file: MadeFile
}) {
  const { t } = useTranslation()
  const [standard, extension] = split(file.name)
  const [stem, setStem] = useState(standard)
  const [mailing, setMailing] = useState(false)
  const [linking, setLinking] = useState(false)
  const [link, setLink] = useState<{ url: string; copied: boolean } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [amounts, setAmounts] = useState(false)
  const { access } = useAuth()
  const mayAddAmounts = access.money.length > 0 && WITH_AMOUNTS.includes(request.template)

  const path = `/v1/farms/${farmId}/exports`
  // The signs a file name cannot have on Windows, like the server does.
  const name = (stem.replace(/[\\/:*?"<>|]+/g, "-").trim() || standard) + extension
  const body: ExportRequest = { ...request, file_name: name }
  // A link or an email holds amounts only when the person says so.
  const shareBody = { ...body, include_amounts: mayAddAmounts && amounts }
  const shared = file.blob === null ? null : new File([file.blob], name, { type: file.blob.type })
  const canShare =
    shared !== null && typeof navigator.canShare === "function" && navigator.canShare({ files: [shared] })

  async function share() {
    if (shared === null) return
    setError(null)
    try {
      await navigator.share({ files: [shared], title: name })
    } catch (caught) {
      // Closing the phone's share sheet is not an error.
      if (!(caught instanceof DOMException && caught.name === "AbortError")) setError("exports.errors.share")
    }
  }

  async function copyLink() {
    setError(null)
    setLinking(true)
    try {
      const { url } = await apiSend<ExportLink>("POST", `${path}/link`, shareBody)
      // Some browsers refuse the clipboard here: the link is shown to copy by hand.
      const copied = await navigator.clipboard.writeText(url).then(
        () => true,
        () => false,
      )
      setLink({ url, copied })
    } catch (caught) {
      setError(exportErrorKey(caught instanceof ApiError ? caught : null))
    }
    setLinking(false)
  }

  return (
    <div className="flex flex-col gap-4">
      <label className="block">
        <span className="mb-1.5 block text-[13px] font-semibold">{t("exports.fileName")}</span>
        <span className="flex items-center gap-2" dir="ltr">
          <input
            className={inputClass}
            value={stem}
            maxLength={180}
            onChange={(change) => {
              setStem(change.target.value)
              setLink(null)
            }}
          />
          <span className="shrink-0 text-[13px] text-mut">{extension}</span>
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        {canShare ? (
          <button type="button" className={`${primaryButton} gap-2`} onClick={() => void share()}>
            <Share2 className="size-4" aria-hidden="true" />
            {t("exports.share")}
          </button>
        ) : null}
        {file.blob !== null ? (
          <button
            type="button"
            className={`${canShare ? outlineButton : primaryButton} gap-2`}
            onClick={() => {
              if (file.blob !== null) save(file.blob, name)
            }}
          >
            <Download className="size-4" aria-hidden="true" />
            {t("exports.download")}
          </button>
        ) : (
          <Link to={printPath(body)} className={`${primaryButton} gap-2`}>
            <Printer className="size-4" aria-hidden="true" />
            {t("exports.openPdf")}
          </Link>
        )}
        <button type="button" className={`${outlineButton} gap-2`} disabled={linking} onClick={() => void copyLink()}>
          <Copy className="size-4" aria-hidden="true" />
          {t("exports.copyLink")}
        </button>
        <button
          type="button"
          className={`${outlineButton} gap-2`}
          aria-expanded={mailing}
          onClick={() => setMailing(!mailing)}
        >
          <Mail className="size-4" aria-hidden="true" />
          {t("exports.email")}
        </button>
      </div>
      {mayAddAmounts ? (
        <label className="flex min-h-11 cursor-pointer items-start gap-3 text-[13px]">
          <input
            type="checkbox"
            className="mt-0.5 size-5 shrink-0 accent-pri"
            checked={amounts}
            onChange={(change) => {
              setAmounts(change.target.checked)
              setLink(null)
            }}
          />
          <span>
            <span className="font-semibold">{t("exports.includeAmounts")}</span>
            <span className="block text-[12px] text-mut">{t("exports.includeAmountsNote")}</span>
          </span>
        </label>
      ) : null}
      {file.blob === null ? <p className="text-[12px] text-mut">{t("exports.pdfNote")}</p> : null}
      {error !== null ? <FormError message={error} /> : null}
      {link !== null ? (
        <div role="status">
          <p className="text-[13px] font-semibold text-pri">
            {t(link.copied ? "exports.linkCopied" : "exports.linkReady")}
          </p>
          <input
            readOnly
            dir="ltr"
            aria-label={t("exports.copyLink")}
            className={`${inputClass} mt-1`}
            value={link.url}
            onFocus={(event) => event.target.select()}
          />
          <p className="mt-1 text-[12px] text-mut">{t("exports.linkNote")}</p>
          {access.kind === "owner" ? (
            <Link
              to="/settings/farm-details#export-links"
              className="inline-flex min-h-11 items-center text-[13px] font-semibold text-pri"
            >
              {t("exports.links.see")}
            </Link>
          ) : null}
        </div>
      ) : null}
      {mailing ? <EmailForm path={path} body={shareBody} fileName={name} /> : null}
    </div>
  )
}
