import { Component, useLayoutEffect, useRef, type ReactNode } from "react"
import { useLocation, useNavigationType } from "react-router"

/** Passed as link state by the bottom tabs: their screens change at once. */
export const INSTANT = { motion: "none" } as const

const DRAWER_CURVE = "cubic-bezier(0.32, 0.72, 0, 1)"
const SLIDE = { duration: 250, easing: DRAWER_CURVE }

function parentOf(path: string): string {
  return path.slice(0, path.lastIndexOf("/"))
}

type Motion = "none" | "push" | "back" | "related" | "fade"

function screenMotion(from: string, to: string, type: string, state: unknown): Motion {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || type === "REPLACE") return "none"
  const wide = window.matchMedia("(min-width: 1024px)").matches
  if (type === "POP" || from.startsWith(`${to}/`)) return wide ? "fade" : "back"
  const instant = (state as { motion?: string } | null)?.motion === INSTANT.motion
  if (wide) return "fade"
  if (instant) return "none"
  return parentOf(from) === parentOf(to) ? "related" : "push"
}

/**
 * A still picture of the screen being left, lying exactly over it: a copy of its elements,
 * out of reach for touch, keyboard and screen readers.
 */
function pictureOf(box: HTMLElement): HTMLElement | null {
  const main = box.closest("main")
  if (main === null) return null
  const room = main.getBoundingClientRect()
  const place = box.getBoundingClientRect()
  const top = Math.max(room.top, place.top)
  const frame = document.createElement("div")
  frame.setAttribute("aria-hidden", "true")
  frame.inert = true
  frame.dataset.leavingScreen = ""
  // Over the new screen and its maps, under the bottom tabs.
  frame.className = "pointer-events-none fixed z-10 overflow-hidden"
  Object.assign(frame.style, {
    left: `${room.left}px`,
    top: `${top}px`,
    width: `${room.width}px`,
    height: `${Math.max(0, room.bottom - top)}px`,
  })
  const sheet = document.createElement("div")
  sheet.className = "relative size-full bg-bg"
  const copy = box.cloneNode(true) as HTMLElement
  // A copied radio button would otherwise take the choice from the one with the same name.
  copy.querySelectorAll("[name]").forEach((field) => field.removeAttribute("name"))
  Object.assign(copy.style, {
    position: "absolute",
    left: `${place.left - room.left}px`,
    top: `${place.top - top}px`,
    width: `${place.width}px`,
  })
  sheet.append(copy)
  frame.append(sheet)
  return frame
}

/** Calls `onLeave` when the address has changed but the page still shows the old screen. */
class BeforeChange extends Component<{ pathname: string; onLeave: (from: string) => void }> {
  getSnapshotBeforeUpdate(before: { pathname: string }): null {
    if (before.pathname !== this.props.pathname) this.props.onLeave(before.pathname)
    return null
  }

  // React asks for this one next to getSnapshotBeforeUpdate.
  componentDidUpdate() {}

  render() {
    return null
  }
}

/**
 * Moves the content when the address changes (P8). Phones: a new screen pushes in; going back,
 * the screen you leave slides out and shows the one before; screens of the same level fade in.
 * Computers: the content fades in. The page itself is never mounted again, so what was typed or
 * opened stays.
 */
export function ScreenMotion({ className, children }: { className: string; children: ReactNode }) {
  const { pathname, state } = useLocation()
  const type = useNavigationType()
  const box = useRef<HTMLDivElement>(null)
  const before = useRef(pathname)
  const leaving = useRef<HTMLElement | null>(null)

  function keepPicture(from: string) {
    leaving.current?.remove()
    leaving.current = null
    if (box.current !== null && screenMotion(from, pathname, type, state) === "back") {
      leaving.current = pictureOf(box.current)
    }
  }

  useLayoutEffect(() => {
    const from = before.current
    if (from === pathname) return
    before.current = pathname
    const page = box.current
    if (page === null) return
    const motion = screenMotion(from, pathname, type, state)
    const side = document.documentElement.dir === "rtl" ? -1 : 1
    if (motion === "related" || motion === "fade") {
      page.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: "ease-out" })
    } else if (motion === "push") {
      page.animate([{ transform: `translateX(${100 * side}%)` }, { transform: "none" }], SLIDE)
    } else if (motion === "back") {
      page.animate([{ transform: `translateX(${-30 * side}%)` }, { transform: "none" }], SLIDE)
      const picture = leaving.current
      const sheet = picture?.firstElementChild
      if (picture !== null && sheet != null) {
        page.closest("main")?.append(picture)
        const out = sheet.animate(
          [{ transform: "none" }, { transform: `translateX(${100 * side}%)` }],
          { ...SLIDE, fill: "forwards" },
        )
        out.onfinish = out.oncancel = () => picture.remove()
      }
    }
  }, [pathname, state, type])

  useLayoutEffect(() => () => leaving.current?.remove(), [])

  return (
    <>
      <BeforeChange pathname={pathname} onLeave={keepPicture} />
      <div ref={box} className={className}>
        {children}
      </div>
    </>
  )
}
