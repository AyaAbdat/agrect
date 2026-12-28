import { cn } from "../../lib/utils"
import { FieldError, FieldLabel } from "../weather/ui"

/** One choice out of a few, as chips tall enough for a finger. */
export function ChoiceRow<T extends string>({
  label,
  options,
  value,
  onChange,
  error,
  hint,
}: {
  label: string
  options: { id: T; label: string }[]
  value: T
  onChange: (next: NoInfer<T>) => void
  error?: string
  hint?: string
}) {
  return (
    <div role="group" aria-label={label}>
      <FieldLabel label={label} />
      <div className="flex flex-wrap gap-2">
        {options.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={value === item.id}
            onClick={() => onChange(item.id)}
            className={cn(
              "inline-flex min-h-11 items-center rounded-full px-4 text-[13px] font-semibold",
              value === item.id ? "bg-pri text-white" : "border border-[#C7D2C9] bg-white text-text",
            )}
          >
            {item.label}
          </button>
        ))}
      </div>
      {hint !== undefined ? <p className="mt-1 text-[12px] text-mut">{hint}</p> : null}
      <FieldError message={error} />
    </div>
  )
}
