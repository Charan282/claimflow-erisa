export type DatasetType =
  | 'accounts'
  | 'claims'
  | 'payments'
  | 'activities'

export type ImportStatus =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'completed_with_issues'
  | 'failed'

export interface ImportRun {
  id: number
  dataset_type: DatasetType
  filename: string
  imported_by: number
  status: ImportStatus
  total_rows: number
  inserted_rows: number
  updated_rows: number
  skipped_rows: number
  rejected_rows: number
  started_at: string
  completed_at: string | null
}

export interface ImportIssue {
  id: number
  import_run_id: number
  row_number: number | null
  error_code: string
  message: string
  severity: 'warning' | 'error'
  resolution_status: string
  created_at: string
}
