import { useEffect, useState } from "react"
import { getToken } from "./auth"

/**
 * An image behind the API's bearer token (farm logo, person photo) as an object URL.
 * `key` changes (e.g. a version number) reload it; null path = no image.
 */
export function useAuthImage(path: string | null, key: string | number = 0): string | null {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (path === null) {
      setUrl(null)
      return
    }
    let cancelled = false
    let created: string | null = null
    const token = getToken()
    fetch(path, { headers: token !== null ? { Authorization: `Bearer ${token}` } : undefined })
      .then(async (response) => {
        if (!response.ok) return null
        return URL.createObjectURL(await response.blob())
      })
      .then((objectUrl) => {
        created = objectUrl
        if (!cancelled) setUrl(objectUrl)
      })
      .catch(() => {
        if (!cancelled) setUrl(null)
      })
    return () => {
      cancelled = true
      if (created !== null) URL.revokeObjectURL(created)
    }
  }, [path, key])
  return url
}

export function initials(name: string | null | undefined): string {
  const words = (name ?? "").trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return "?"
  return words
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("")
}
