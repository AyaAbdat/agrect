import type { Part } from "../../lib/access"

export type ExportTemplate = "pivot_costs" | "irrigation_log" | "attendance" | "stock"
export type ExportFormat = "xlsx" | "docx" | "pdf"
export type ExportLanguage = "fr" | "ar" | "en"

/** The templates, in the order of the picker; a new one only needs a line here and on the server. */
export const TEMPLATES: { id: ExportTemplate; part: Part; filter: ("blocks" | "pivots" | "people")[] }[] = [
  { id: "pivot_costs", part: "pivots_gensets", filter: ["pivots"] },
  { id: "irrigation_log", part: "irrigation_fertigation", filter: ["blocks", "people"] },
  { id: "attendance", part: "team_tasks", filter: ["people"] },
  { id: "stock", part: "pests_spraying", filter: ["blocks"] },
]

export type ExportRequest = {
  template: ExportTemplate
  format: ExportFormat
  language: ExportLanguage
  from: string
  to: string
  block_ids: string[]
  worker_ids: string[]
  file_name?: string
}

export type PrintData = {
  file_name: string
  farm_name: string
  title: string
  period: string
  scope: string
  notes: string[]
  tables: {
    title: string
    columns: { label: string; numeric: boolean }[]
    rows: string[][]
    total: string[] | null
    empty: string
  }[]
}

/** Templates with money columns; only those offer the "include amounts" box. */
export const WITH_AMOUNTS: ExportTemplate[] = ["pivot_costs", "attendance", "stock"]

/** One line of the owner's log of links. */
export type ExportLinkRow = {
  id: string
  file_name: string
  created_by_name: string
  created_at: string
  expires_at: string
  include_amounts: boolean
  status: "active" | "expired" | "revoked"
  revoked_at: string | null
  revoked_by_name: string | null
  version: number
}

export type ExportLink = { url: string; file_name: string; expires_at: string }

/** The printable page keeps the request in its address, so it can be reloaded. */
export function printPath(request: ExportRequest): string {
  const params = new URLSearchParams({
    template: request.template,
    language: request.language,
    from: request.from,
    to: request.to,
  })
  if (request.file_name !== undefined) params.set("name", request.file_name)
  for (const id of request.block_ids) params.append("block", id)
  for (const id of request.worker_ids) params.append("person", id)
  return `/exports/print?${params.toString()}`
}
