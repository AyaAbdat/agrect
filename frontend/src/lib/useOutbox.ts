import { useEffect, useState } from "react"
import { listOutbox, subscribeOutbox, type OutboxItem } from "./outbox"

export function useOnline(): boolean {
  const [online, setOnline] = useState(navigator.onLine)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener("online", on)
    window.addEventListener("offline", off)
    return () => {
      window.removeEventListener("online", on)
      window.removeEventListener("offline", off)
    }
  }, [])
  return online
}

export function useOutboxItems(): OutboxItem[] {
  const [items, setItems] = useState<OutboxItem[]>([])
  useEffect(() => {
    let alive = true
    const load = () => {
      void listOutbox().then((list) => {
        if (alive) setItems(list)
      })
    }
    load()
    const stop = subscribeOutbox(load)
    return () => {
      alive = false
      stop()
    }
  }, [])
  return items
}
