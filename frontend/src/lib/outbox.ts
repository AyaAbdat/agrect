/**
 * Offline outbox (D-122): entries made without a connection are kept in IndexedDB on the
 * device and sent in order when the connection returns. Only creation requests from the
 * field go through it (trap counts, journal entries, irrigation logs, quick captures).
 */
import { ApiError, apiSend, apiUpload } from "./api"
import { getToken } from "./auth"

type FormPart = { name: string; value: string | Blob; filename?: string }
export type OutboxItem = {
  id: string
  created_at: string
  method: "POST" | "PUT" | "PATCH"
  url: string
  label: string
  body?: unknown
  form?: FormPart[]
  headers?: Record<string, string>
  error?: string
  /** Account that made the entry; only that account's session sends it. */
  user: string | null
}
export type Queued = { queued: true; data?: undefined }
export type Sent<T> = { queued: false; data: T }

const DB = "agrect-outbox"
const STORE = "items"
const listeners = new Set<() => void>()
let flushing = false

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB, 1)
    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE, { keyPath: "id" })
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function run<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDb()
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode)
    const request = work(tx.objectStore(STORE))
    tx.oncomplete = () => {
      db.close()
      resolve(request.result)
    }
    tx.onerror = () => {
      db.close()
      reject(tx.error)
    }
  })
}

export async function listOutbox(): Promise<OutboxItem[]> {
  try {
    const items = await run<OutboxItem[]>("readonly", (s) => s.getAll() as IDBRequest<OutboxItem[]>)
    return items.sort((a, b) => a.created_at.localeCompare(b.created_at))
  } catch {
    return []
  }
}

function notify() {
  for (const listener of listeners) listener()
}

const deliveredListeners = new Set<() => void>()

/** Called after a flush sent at least one kept entry, so screens can refetch. */
export function onOutboxDelivered(listener: () => void): () => void {
  deliveredListeners.add(listener)
  return () => deliveredListeners.delete(listener)
}

export function subscribeOutbox(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

async function put(item: OutboxItem) {
  await run("readwrite", (s) => s.put(item))
  notify()
}

export async function removeOutboxItem(id: string) {
  await run("readwrite", (s) => s.delete(id))
  notify()
}

function currentUser(): string | null {
  const token = getToken()
  if (token === null) return null
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as {
      sub?: string
    }
    return payload.sub ?? null
  } catch {
    return null
  }
}

function newId(): string {
  return typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function offlineError(err: unknown): boolean {
  return err instanceof ApiError && err.status === 0
}

async function deliver(item: OutboxItem): Promise<unknown> {
  if (item.form !== undefined) {
    const form = new FormData()
    for (const part of item.form) {
      if (part.value instanceof Blob) form.append(part.name, part.value, part.filename)
      else form.append(part.name, part.value)
    }
    return apiUpload(item.url, form, undefined, {
      method: item.method === "PATCH" ? "POST" : item.method,
      headers: item.headers,
    })
  }
  return apiSend(item.method, item.url, item.body, item.headers)
}

/**
 * Sends now when online; keeps the entry on the device when there is no connection.
 * A refusal from the server (validation, conflict) is thrown as usual.
 */
export async function sendOrKeep<T>(
  entry: Omit<OutboxItem, "id" | "created_at" | "user">,
): Promise<Queued | Sent<T>> {
  const item: OutboxItem = {
    ...entry,
    id: newId(),
    created_at: new Date().toISOString(),
    user: currentUser(),
  }
  if (!navigator.onLine) {
    await put(item)
    return { queued: true }
  }
  try {
    return { queued: false, data: (await deliver(item)) as T }
  } catch (err: unknown) {
    if (offlineError(err)) {
      await put(item)
      return { queued: true }
    }
    throw err
  }
}

/** Sends kept entries in order; stops at the first network failure. */
export async function flushOutbox(): Promise<void> {
  if (flushing || !navigator.onLine) return
  flushing = true
  let delivered = 0
  try {
    const me = currentUser()
    if (me === null) return
    for (const item of await listOutbox()) {
      if (item.error !== undefined || item.user !== me) continue
      try {
        await deliver(item)
        await removeOutboxItem(item.id)
        delivered += 1
      } catch (err: unknown) {
        if (offlineError(err)) break
        if (err instanceof ApiError && err.status === 401) break
        await put({ ...item, error: err instanceof ApiError ? err.code : "network_error" })
      }
    }
  } finally {
    flushing = false
    notify()
    if (delivered > 0) for (const listener of deliveredListeners) listener()
  }
}

export async function retryOutboxItem(id: string): Promise<void> {
  const item = (await listOutbox()).find((i) => i.id === id)
  if (item === undefined) return
  await put({ ...item, error: undefined })
  await flushOutbox()
}

let started = false
export function startOutbox(): void {
  if (started) return
  started = true
  window.addEventListener("online", () => void flushOutbox())
  window.setInterval(() => void flushOutbox(), 60_000)
  void flushOutbox()
}
