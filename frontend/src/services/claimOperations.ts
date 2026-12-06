export const ACTIVITY_TYPES = [
  'Call',
  'Email',
  'Chat',
  'Note',
] as const

export type ActivityType = typeof ACTIVITY_TYPES[number]

export const CLAIM_STATUSES = [
  'New',
  'In Review',
  'Appealed',
  'Paid',
  'Denied - Final',
] as const

export type ClaimStatus = typeof CLAIM_STATUSES[number]

export interface ActivityInput {
  activity_date: string
  activity_type: ActivityType
  note: string
}

export interface CorrectionInput extends ActivityInput {
  reason: string
  expected_correction_id: number | null
}

export interface LifecycleRevision {
  expected_status: string
  expected_workflow_updated_at: string | null
}

export interface StatusInput extends LifecycleRevision {
  new_status: ClaimStatus
  reason: string | null
}

export interface ReopenInput extends LifecycleRevision {
  reason: string
}

export interface LifecycleResult {
  claim_id: number
  previous_status: ClaimStatus
  status: ClaimStatus
  workflow_updated_at: string
  audit_id: number
}

export interface StatusHistoryItem {
  audit_id: number
  action: string
  previous_status: ClaimStatus
  status: ClaimStatus
  analyst_id: number
  reason: string | null
  created_at: string
}

export interface StatusHistory {
  claim_id: number
  status: ClaimStatus
  workflow_updated_at: string | null
  items: StatusHistoryItem[]
  total: number
  offset: number
  limit: number
}

export class ClaimOperationError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ClaimOperationError'
    this.status = status
  }
}

async function operation<T>(
  endpoint: string,
  method: 'GET' | 'POST' | 'PATCH',
  payload?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(`/api/claims${endpoint}`, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    signal,
    headers: {
      Accept: 'application/json',
      ...(payload === undefined
        ? {}
        : { 'Content-Type': 'application/json' }),
    },
    body: payload === undefined
      ? undefined
      : JSON.stringify(payload),
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session expired. Please sign in again.',
      403: 'This operation is not authorized.',
      404: 'The requested record was not found.',
      409: 'This record changed. Refresh before submitting again.',
      422: 'The requested operation is invalid.',
    }

    let message = messages[response.status]
      ?? 'Unable to complete the operation. Refresh before retrying.'

    if (response.status === 422) {
      const body = await response.json().catch(() => null)

      if (typeof body?.detail === 'string') {
        message = body.detail
      }
    }

    throw new ClaimOperationError(
      response.status,
      message,
    )
  }

  return await response.json() as T
}

export function createActivity(
  claimId: number,
  payload: ActivityInput,
) {
  return operation<{
    activity_id: number
    claim_id: number
  }>(`/${claimId}/activities`, 'POST', payload)
}

export function correctActivity(
  claimId: number,
  activityId: number,
  payload: CorrectionInput,
) {
  return operation<{
    activity_id: number
    claim_id: number
    correction_id: number
  }>(
    `/${claimId}/activities/${activityId}/corrections`,
    'POST',
    payload,
  )
}

export function updateClaimStatus(
  claimId: number,
  payload: StatusInput,
) {
  return operation<LifecycleResult>(
    `/${claimId}/status`,
    'PATCH',
    payload,
  )
}

export function reopenClaim(
  claimId: number,
  payload: ReopenInput,
) {
  return operation<LifecycleResult>(
    `/${claimId}/reopen`,
    'POST',
    payload,
  )
}

export function getStatusHistory(
  claimId: number,
  offset = 0,
  limit = 25,
  signal?: AbortSignal,
) {
  return operation<StatusHistory>(
    `/${claimId}/status-history?offset=${offset}&limit=${limit}`,
    'GET',
    undefined,
    signal,
  )
}
