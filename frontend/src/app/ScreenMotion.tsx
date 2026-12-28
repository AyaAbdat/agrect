import { useLayoutEffect, useRef, type ReactNode } from "react"
import { useLocation, useNavigationType } from "react-router"

/** Passed as link state by the bottom tabs: their screens change at once. */
export const INSTANT = { motion: "none" } as const

const DRAWER_CURVE = "cubic-bezier(0.32, 0.72, 0, 1)"

function parentOf(path: string): string {
  return path.slice(0, path.lastIndexOf("/"))
}

function screenMotion(
  from: string,
  to: string,
  type: string,
  state: unknown,
): "none" | "push" | "back" | "related" {
  if (type === "REPLACE") return "none"
  if (type === "POP" || from.startsWith(`${to}/`)) return "back"
  if ((state as { motion?: string } | null)?.motion === INSTANT.motion) return "none"
  return parentOf(from) === parentOf(to) ? "related" : "push"
}

/**
 * Moves the content when the address changes (P8). Phones: a new screen pushes in, going back
 * comes from the other side, screens of the same level fade in. Computers: the content fades in.
 * The page itself is never mounted again, so what was typed or opened stays.
 */
export function ScreenMotion({ className, children }: { className: string; children: ReactNode }) {
  const { pathname, state } = useLocation()
  const type = useNavigationType()
  const box = useRef<HTMLDivElement>(null)
  const before = useRef(pathname)

  useLayoutEffect(() => {
    const from = before.current
    if (from === pathname) return
    before.current = pathname
    if (box.current === null || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return
    const motion = screenMotion(from, pathname, type, state)
    const wide = window.matchMedia("(min-width: 1024px)").matches
    if (motion === "related" || (wide && type !== "REPLACE")) {
      box.current.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: "ease-out" })
    } else if (motion !== "none") {
      const start = document.documentElement.dir === "rtl" ? -100 : 100
      const x = motion === "push" ? start : -start
      box.current.animate([{ transform: `translateX(${x}%)` }, { transform: "none" }], {
        duration: 250,
        easing: DRAWER_CURVE,
      })
    }
  }, [pathname, state, type])

  return (
    <div ref={box} className={className}>
      {children}
    </div>
  )
}
