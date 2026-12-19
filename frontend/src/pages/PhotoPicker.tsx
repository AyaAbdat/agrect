import { useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { Camera } from "lucide-react"
import { cropSquare } from "../lib/cropSquare"
import { initials } from "../lib/useAuthImage"

/** Optional photo: camera or gallery, cropped to a square and shown in a circle; initials by default. */
export function PhotoPicker({ name, onChange }: { name: string; onChange: (photo: Blob | null) => void }) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const [preview, setPreview] = useState<string | null>(null)
  useEffect(() => () => {
    if (preview !== null) URL.revokeObjectURL(preview)
  }, [preview])
  async function pick(file: File | undefined) {
    if (file === undefined) return
    const cropped = await cropSquare(file)
    setPreview(URL.createObjectURL(cropped))
    onChange(cropped)
  }
  return (
    <div className="flex items-center gap-3">
      {preview !== null ? (
        <img src={preview} alt="" className="size-16 rounded-full object-cover" />
      ) : (
        <span className="flex size-16 items-center justify-center rounded-full bg-mint text-[18px] font-bold text-pri" aria-hidden="true">
          {initials(name)}
        </span>
      )}
      <div className="flex flex-col gap-1">
        <button
          type="button"
          className="inline-flex h-11 items-center gap-2 rounded-full border border-line bg-white px-4 text-[13px] font-semibold"
          onClick={() => input.current?.click()}
        >
          <Camera className="size-4" aria-hidden="true" />
          {t(preview !== null ? "invite.changePhoto" : "invite.addPhoto")}
        </button>
        {preview !== null ? (
          <button
            type="button"
            className="self-start text-[12px] font-semibold text-mut"
            onClick={() => {
              setPreview(null)
              onChange(null)
            }}
          >
            {t("invite.removePhoto")}
          </button>
        ) : (
          <span className="text-[12px] text-mut">{t("invite.photoOptional")}</span>
        )}
      </div>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="hidden"
        onChange={(event) => void pick(event.target.files?.[0])}
      />
    </div>
  )
}
