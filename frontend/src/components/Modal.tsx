import { useEffect, useRef } from "react"
import type { ReactNode } from "react"

/**
 * Centered dialog on desktop, bottom sheet on phones (12 Dec design: invite, edit access).
 * Closes on Escape and on the backdrop; focus moves into the dialog when it opens.
 */
export function Modal({
  open,
  onClose,
  title,
  sub,
  children,
  footer,
  labelledBy,
}: {
  open: boolean
  onClose: () => void
  title: string
  sub?: string
  children: ReactNode
  footer?: ReactNode
  labelledBy: string
}) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    panel.current?.focus()
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center sm:p-4">
      <div className="absolute inset-0 bg-black/40 animate-in fade-in duration-200" onClick={onClose} />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        className="relative flex max-h-[92dvh] w-full flex-col rounded-t-2xl bg-white outline-none animate-in slide-in-from-bottom duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] sm:max-w-[660px] sm:rounded-2xl sm:fade-in sm:zoom-in-95 sm:slide-in-from-bottom-0 sm:duration-200 sm:ease-out"
      >
        <div className="shrink-0 px-5 pt-5 pb-3 sm:px-6">
          <h2 id={labelledBy} className="text-[18px] font-bold">
            {title}
          </h2>
          {sub !== undefined ? <p className="mt-1 text-[13px] text-mut">{sub}</p> : null}
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-4 sm:px-6">{children}</div>
        {footer !== undefined ? (
          <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-line px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  )
}

export function Switch({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean
  onChange: (next: boolean) => void
  label: string
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-7 w-12 shrink-0 items-center rounded-full transition-colors duration-150 ease-out before:absolute before:-inset-2 before:content-[''] disabled:opacity-50 ${
        checked ? "bg-pri" : "bg-[#D1D5DB]"
      }`}
    >
      <span
        className={`inline-block size-5 rounded-full bg-white shadow transition-transform duration-150 ease-out ${
          checked ? "translate-x-6 rtl:-translate-x-6" : "translate-x-1 rtl:-translate-x-1"
        }`}
      />
    </button>
  )
}
