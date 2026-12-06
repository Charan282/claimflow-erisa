export type DeadlineBucket =
  | 'overdue'
  | 'due_today'
  | 'due_soon'
  | 'due_later'
  | 'future'
  | 'unknown'

export interface QueueItem {
  claim_id: number
  account_id: string
  claim_number: string
  hospital_name: string
  payer_name: string | null
  status: string
  expected_amount_cents: number
  recovered_amount_cents: number
  outstanding_amount_cents: number
  payment_count: number
  appeal_deadline: string | null
  days_remaining: number | null
  deadline_bucket: DeadlineBucket
  next_follow_up: string | null
  warnings: string[]
}

export interface QueueSummary {
  eligible_claims: number
  outstanding_amount_cents: number
  overdue: number
  due_today: number
  due_soon: number
  due_later: number
  future: number
  unknown: number
  paid_status_discrepancies: number
}

export interface QueueResponse {
  as_of: string
  summary: QueueSummary
  items: QueueItem[]
  total: number
  offset: number
  limit: number
}

export type QueueSortMode = 'priority' | 'outstanding'

export interface QueueFilters {
  sort_by?: QueueSortMode
  search?: string
  status?: string
  deadline_bucket?: string
  account_id?: string
  offset: number
  limit: number
}
