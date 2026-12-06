import type {
  QueueFilters,
  QueueResponse,
} from '../types/claims'

export async function getClaimQueue(
  filters: QueueFilters,
  signal?: AbortSignal,
): Promise<QueueResponse> {
  const params = new URLSearchParams()

  params.set('sort_by', filters.sort_by ?? 'priority')

  params.set('offset', String(filters.offset))
  params.set('limit', String(filters.limit))

  if (filters.search?.trim()) {
    params.set('search', filters.search.trim())
  }

  if (filters.status) {
    params.set('status', filters.status)
  }

  if (filters.deadline_bucket) {
    params.set(
      'deadline_bucket',
      filters.deadline_bucket,
    )
  }

  if (filters.account_id) {
    params.set('account_id', filters.account_id)
  }

  const response = await fetch(
    `/api/claims/queue?${params.toString()}`,
    {
      credentials: 'same-origin',
      cache: 'no-store',
      signal,
      headers: {
        Accept: 'application/json',
      },
    },
  )

  if (response.status === 401) {
    throw new Error(
      'Your session has expired. Please sign in again.',
    )
  }

  if (!response.ok) {
    throw new Error(
      'Unable to load the claims queue. Please retry.',
    )
  }

  return await response.json() as QueueResponse
}
