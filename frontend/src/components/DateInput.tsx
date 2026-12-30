import { Popover } from "@base-ui/react/popover"
import { ChevronLeft, ChevronRight } from "lucide-react"
import {
  forwardRef,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
  type ButtonHTMLAttributes,
} from "react"
import { useTranslation } from "react-i18next"
import { addDays, isWeekend, sundayOf } from "../lib/weeks"

/**
 * The event date fields hand to `onChange`/`onBlur`: its target is a hidden input that
 * holds the ISO value, so both `change.target.value` and react-hook-form's
 * `register()` work as with a native `<input type="date">`.
 */
export type DateChange = {
  target: HTMLInputElement
  currentTarget: HTMLInputElement
  type: string
}

type Props = Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "value" | "onChange" | "type" | "onBlur"
> & {
  value?: string | number | readonly string[] | null
  onChange?: (change: DateChange) => unknown
  onBlur?: (event: DateChange) => unknown
  min?: string | number
  max?: string | number
  required?: boolean
  readOnly?: boolean
  name?: string
  placeholder?: string
}

const DEFAULT_CLASS = "h-10 w-full rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[13px]"

function lang(language: string): string {
  return language.startsWith("ar") ? "ar" : language.startsWith("en") ? "en" : "fr"
}

function localToday(): string {
  const now = new Date()
  const mm = String(now.getMonth() + 1).padStart(2, "0")
  const dd = String(now.getDate()).padStart(2, "0")
  return `${now.getFullYear()}-${mm}-${dd}`
}

function utcNoon(iso: string): Date {
  return new Date(`${iso}T12:00:00Z`)
}

function format(iso: string, locale: string, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(`${locale}-u-nu-latn`, {
    ...options,
    timeZone: "UTC",
  }).format(utcNoon(iso))
}

function monthStart(iso: string): string {
  return `${iso.slice(0, 7)}-01`
}

function shiftMonth(firstOfMonth: string, months: number): string {
  const [year, month] = firstOfMonth.split("-").map(Number)
  const total = (year ?? 1970) * 12 + ((month ?? 1) - 1) + months
  const nextYear = Math.floor(total / 12)
  const nextMonth = (total % 12) + 1
  return `${nextYear}-${String(nextMonth).padStart(2, "0")}-01`
}

/**
 * Date field with AGRECT's own calendar: weeks start on Sunday and Friday–Saturday,
 * the weekend, are shaded (urgent fix 5). Drop-in for `<input type="date">`:
 * `value` is an ISO date or "", `onChange` gets `{ target: { value } }`.
 */
export const DateInput = forwardRef<HTMLInputElement, Props & { lang?: string }>(function DateInput(
  {
    value,
    onChange,
    onBlur,
    min,
    max,
    required,
    readOnly,
    disabled,
    placeholder,
    className,
    name,
    dir: ignoredDir,
    lang: ignoredLang,
    ...rest
  },
  ref,
) {
  // Native date inputs needed dir="ltr" lang="en" for Western digits; the calendar formats its own.
  void ignoredDir
  void ignoredLang
  const { t, i18n } = useTranslation()
  const locale = lang(i18n.resolvedLanguage ?? i18n.language)
  const hidden = useRef<HTMLInputElement>(null)
  useImperativeHandle(ref, () => hidden.current as HTMLInputElement)
  // Uncontrolled use (react-hook-form register): the form writes the hidden input.
  const controlled = value !== undefined
  const [own, setOwn] = useState("")
  useLayoutEffect(() => {
    if (!controlled && hidden.current !== null && hidden.current.value !== own)
      setOwn(hidden.current.value)
  })
  const raw = controlled ? value : own
  const current = typeof raw === "string" && /^\d{4}-\d{2}-\d{2}$/.test(raw) ? raw : ""
  const minIso = min === undefined ? "" : String(min)
  const maxIso = max === undefined ? "" : String(max)
  const today = localToday()
  const [open, setOpen] = useState(false)
  const [month, setMonth] = useState(monthStart(current || today))

  function emit(next: string) {
    const input = hidden.current
    if (input === null) return
    input.value = next
    if (!controlled) setOwn(next)
    onChange?.({ target: input, currentTarget: input, type: "change" })
  }
  function pick(next: string) {
    emit(next)
    setOpen(false)
  }
  const allowed = (iso: string) =>
    (minIso === "" || iso >= minIso) && (maxIso === "" || iso <= maxIso)

  const gridStart = sundayOf(month)
  const days = Array.from({ length: 42 }, (_, index) => addDays(gridStart, index))
  const weekdays = days.slice(0, 7)

  return (
    <>
      <input
        ref={hidden}
        type="hidden"
        name={name}
        defaultValue={controlled ? current : undefined}
      />
      <Popover.Root
        open={open}
        onOpenChange={(next) => {
          if (next) setMonth(monthStart(current || today))
          setOpen(next)
        }}
      >
        <Popover.Trigger
          {...rest}
          type="button"
          disabled={disabled || readOnly}
          data-date-value={current}
          aria-required={required || undefined}
          onBlur={() => {
            if (hidden.current !== null && onBlur !== undefined)
              onBlur({
                target: hidden.current,
                currentTarget: hidden.current,
                type: "blur",
              })
          }}
          className={`${className ?? DEFAULT_CLASS} inline-flex items-center justify-between gap-2 text-start disabled:cursor-not-allowed disabled:opacity-60`}
        >
          <span className={current === "" ? "text-mut" : ""} dir="auto">
            {current === ""
              ? (placeholder ?? t("dateInput.choose"))
              : format(current, locale, {
                  day: "numeric",
                  month: "short",
                  year: "numeric",
                })}
          </span>
          <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4 shrink-0 text-mut">
            <rect x="2" y="3" width="12" height="11" rx="2" fill="none" stroke="currentColor" />
            <path d="M2 6.5h12M5 1.5v3M11 1.5v3" stroke="currentColor" />
          </svg>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Positioner className="isolate z-[90] outline-none" sideOffset={6} align="start">
            <Popover.Popup className="w-[296px] rounded-xl border border-line bg-white p-3 text-[13px] text-text shadow-lg outline-none">
              <div className="mb-2 flex items-center justify-between">
                <button
                  type="button"
                  className="inline-flex size-8 items-center justify-center rounded-full hover:bg-[#F1F5F2]"
                  aria-label={t("dateInput.previousMonth")}
                  onClick={() => setMonth(shiftMonth(month, -1))}
                >
                  <ChevronLeft className="size-4 rtl:rotate-180" />
                </button>
                <span className="font-bold" dir="auto">
                  {format(month, locale, { month: "long", year: "numeric" })}
                </span>
                <button
                  type="button"
                  className="inline-flex size-8 items-center justify-center rounded-full hover:bg-[#F1F5F2]"
                  aria-label={t("dateInput.nextMonth")}
                  onClick={() => setMonth(shiftMonth(month, 1))}
                >
                  <ChevronRight className="size-4 rtl:rotate-180" />
                </button>
              </div>
              <div className="grid grid-cols-7 gap-y-1 text-center" role="grid">
                {weekdays.map((day) => (
                  <span
                    key={`head-${day}`}
                    role="columnheader"
                    className={`py-1 text-[11px] font-semibold text-mut ${isWeekend(day) ? "rounded-md bg-[#EEF1EC]" : ""}`}
                  >
                    {format(day, locale, { weekday: "narrow" })}
                  </span>
                ))}
                {days.map((day) => {
                  const inMonth = day.slice(0, 7) === month.slice(0, 7)
                  const selected = day === current
                  const ok = allowed(day)
                  const weekend = isWeekend(day)
                  return (
                    <button
                      key={day}
                      type="button"
                      role="gridcell"
                      disabled={!ok}
                      aria-selected={selected}
                      aria-label={format(day, locale, {
                        weekday: "long",
                        day: "numeric",
                        month: "long",
                        year: "numeric",
                      })}
                      data-weekend={weekend || undefined}
                      onClick={() => pick(day)}
                      className={[
                        "mx-auto inline-flex size-9 items-center justify-center rounded-full text-[13px]",
                        weekend && !selected ? "bg-[#EEF1EC]" : "",
                        selected ? "bg-pri font-bold text-white" : "hover:bg-[#E3EDE5]",
                        !selected && day === today ? "ring-1 ring-pri" : "",
                        inMonth ? "" : "text-[#9CA3AF]",
                        ok ? "" : "cursor-not-allowed opacity-35",
                      ].join(" ")}
                    >
                      {Number(day.slice(8))}
                    </button>
                  )
                })}
              </div>
              <div className="mt-2 flex items-center justify-between gap-2 border-t border-line pt-2">
                <span className="flex items-center gap-1.5 text-[11px] text-mut">
                  <span className="inline-block size-3 rounded-sm bg-[#EEF1EC]" />
                  {t("dateInput.weekend")}
                </span>
                <div className="flex gap-1">
                  {!required && current !== "" ? (
                    <button
                      type="button"
                      className="rounded-full px-3 py-1 text-[12px] font-semibold text-mut hover:bg-[#F1F5F2]"
                      onClick={() => pick("")}
                    >
                      {t("dateInput.clear")}
                    </button>
                  ) : null}
                  {allowed(today) ? (
                    <button
                      type="button"
                      className="rounded-full px-3 py-1 text-[12px] font-semibold text-pri hover:bg-[#E3EDE5]"
                      onClick={() => pick(today)}
                    >
                      {t("dateInput.today")}
                    </button>
                  ) : null}
                </div>
              </div>
            </Popover.Popup>
          </Popover.Positioner>
        </Popover.Portal>
      </Popover.Root>
    </>
  )
})
