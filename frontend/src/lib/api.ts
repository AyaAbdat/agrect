import { clearToken, getToken } from "./auth"

let onUnauthorized: (() => void) | null = null

export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, string>

  constructor(
    status: number,
    code: string,
    fields: Record<string, string> = {},
  ) {
    super(code)
    this.name = "ApiError"
    this.status = status
    this.code = code
    this.fields = fields
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null
}

function parseErrorBody(status: number, body: unknown): ApiError {
  if (!isRecord(body)) {
    return new ApiError(status, "network_error")
  }
  const code =
    typeof body.code === "string" && body.code !== ""
      ? body.code
      : "network_error"
  const fields: Record<string, string> = {}
  if (isRecord(body.fields)) {
    for (const [key, value] of Object.entries(body.fields)) {
      if (typeof value === "string") fields[key] = value
    }
  }
  return new ApiError(status, code, fields)
}

async function errorFromResponse(response: Response): Promise<ApiError> {
  try {
    const body: unknown = await response.json()
    return parseErrorBody(response.status, body)
  } catch {
    return new ApiError(response.status, "network_error")
  }
}

export async function apiSend<T>(
  method: string,
  path: string,
  body?: unknown,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const headers: Record<string, string> = { ...extraHeaders }
  if (body !== undefined) headers["Content-Type"] = "application/json"
  const token = getToken()
  if (token !== null) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: Object.keys(headers).length > 0 ? headers : undefined,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "network_error")
  }
  if (!response.ok) {
    const error = await errorFromResponse(response)
    if (response.status === 401) {
      clearToken()
      onUnauthorized?.()
    }
    throw error
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function apiGet<T>(path: string): Promise<T> {
  return apiSend<T>("GET", path)
}

export function apiUpload<T>(
  path: string,
  formData: FormData,
  onProgress?: (percent: number) => void,
  options?: { method?: "POST" | "PUT"; headers?: Record<string, string> },
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(options?.method ?? "POST", path)
    const token = getToken()
    if (token !== null) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`)
    }
    for (const [name, value] of Object.entries(options?.headers ?? {})) {
      xhr.setRequestHeader(name, value)
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)))
      }
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(100)
        if (xhr.status === 204 || xhr.responseText === "") {
          resolve(undefined as T)
          return
        }
        try {
          resolve(JSON.parse(xhr.responseText) as T)
        } catch {
          reject(new ApiError(xhr.status, "network_error"))
        }
        return
      }
      let body: unknown = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        body = null
      }
      const error = parseErrorBody(xhr.status, body)
      if (xhr.status === 401) {
        clearToken()
        onUnauthorized?.()
      }
      reject(error)
    }
    xhr.onerror = () => {
      reject(new ApiError(0, "network_error"))
    }
    xhr.onabort = () => {
      reject(new ApiError(0, "network_error"))
    }
    xhr.send(formData)
  })
}

/** POST whose answer is a file; the name comes from Content-Disposition. */
export async function apiDownload(
  path: string,
  body: unknown,
): Promise<{ blob: Blob; fileName: string | null }> {
  const headers: Record<string, string> = { "Content-Type": "application/json" }
  const token = getToken()
  if (token !== null) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(path, { method: "POST", headers, body: JSON.stringify(body) })
  } catch {
    throw new ApiError(0, "network_error")
  }
  if (!response.ok) {
    const error = await errorFromResponse(response)
    if (response.status === 401) {
      clearToken()
      onUnauthorized?.()
    }
    throw error
  }
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(response.headers.get("Content-Disposition") ?? "")
  return {
    blob: await response.blob(),
    fileName: encoded === null ? null : decodeURIComponent(encoded[1]),
  }
}

export async function apiFetchBlob(
  path: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token !== null) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(path, {
      method: "GET",
      headers: Object.keys(headers).length > 0 ? headers : undefined,
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error
    }
    throw new ApiError(0, "network_error")
  }
  if (!response.ok) {
    const error = await errorFromResponse(response)
    if (response.status === 401) {
      clearToken()
      onUnauthorized?.()
    }
    throw error
  }
  return response.blob()
}
