import { apiFetchBlob } from "../../lib/api"

/** Opens a stored file (PDF or image) in a new tab; the API needs the auth header. */
export async function openFile(path: string): Promise<void> {
  const blob = await apiFetchBlob(path)
  const url = URL.createObjectURL(blob)
  window.open(url, "_blank", "noopener")
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

export const FILE_ACCEPT = "application/pdf,image/jpeg,image/png,image/webp"
