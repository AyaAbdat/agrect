export type AuditPack = {
  farm_name: string
  season: number
  date_from: string
  date_to: string
  generated_on: string
  readiness: {
    records_incomplete: number
    records_total: number
    documents_expired: number
    qualifications_expired: number
    permits_expired: number
    equipment_failed: number
    analyses: number
    files: number
  }
  qualifications: {
    id: string
    worker_name: string
    kind: string
    title: string | null
    obtained_on: string
    expires_on: string | null
    valid: boolean
    has_file: boolean
  }[]
}
