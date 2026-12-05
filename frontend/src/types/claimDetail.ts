export interface FinancialSummary {
  expected_amount_cents: number
  recovered_amount_cents: number
  outstanding_amount_cents: number
  overpayment_amount_cents: number
  payment_count: number
  recovery_percentage: string | null
}

export interface ClaimDetail {
  claim_id: number
  account_id: string
  hospital_name: string
  claim_number: string
  patient_ref: string
  payer_name: string | null
  date_of_service: string
  billed_amount_cents: number
  denial_date: string
  denial_received_date: string | null
  denial_reason: string
  source_status: string
  status: string
  next_follow_up: string | null
  source_created_at: string
  workflow_updated_at: string | null
  created_at: string
  updated_at: string
  appeal_deadline: string | null
  days_remaining: number | null
  deadline_requires_review: boolean
  is_finally_denied: boolean
  warnings: string[]
  financial: FinancialSummary
  activity_count: number
  version_count: number
}

export interface ClaimLookupItem {
  claim_id: number
  account_id: string
  hospital_name: string
  claim_number: string
  payer_name: string | null
  status: string
  expected_amount_cents: number
  recovered_amount_cents: number
  outstanding_amount_cents: number
}

export interface PaymentRecord {
  id: number
  payment_date: string
  amount_cents: number
  reference: string
  import_run_id: number
  created_at: string
}

export interface ActivityCorrection {
  id: number
  previous_values: Record<string, unknown>
  corrected_values: Record<string, unknown>
  reason: string
  corrected_by: number
  corrected_at: string
}

export interface ActivityRecord {
  id: number
  activity_date: string
  activity_type: string
  author_name: string
  note: string
  user_id: number | null
  import_run_id: number | null
  created_at: string
  is_imported: boolean
  corrections: ActivityCorrection[]
}

export interface ClaimVersion {
  id: number
  source_created_at: string
  snapshot: Record<string, unknown>
  import_run_id: number
  imported_at: string
  is_current: boolean
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  offset: number
  limit: number
}
