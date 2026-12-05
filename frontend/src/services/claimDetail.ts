import type {
  ClaimDetail,
  ClaimLookupItem,
  PaymentRecord,
  ActivityRecord,
  ClaimVersion,
  PaginatedResponse,
} from '../types/claimDetail'

async function request<T>(
  endpoint: string,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(
    `/api/claims${endpoint}`,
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

  if (response.status === 404) {
    throw new Error('Claim not found.')
  }

  if (!response.ok) {
    throw new Error(
      'Unable to load claim information. Please retry.',
    )
  }

  return await response.json() as T
}

export function getClaimDetail(
  claimId: number,
  signal?: AbortSignal,
) {
  return request<ClaimDetail>(
    `/${claimId}`,
    signal,
  )
}

export function searchClaims(
  search: string,
  status: string,
  offset: number,
  limit: number,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams({
    offset: String(offset),
    limit: String(limit),
  })

  if (search.trim()) {
    params.set('search', search.trim())
  }

  if (status) {
    params.set('status', status)
  }

  return request<PaginatedResponse<ClaimLookupItem>>(
    `?${params.toString()}`,
    signal,
  )
}

function history<T>(
  claimId: number,
  resource: string,
  offset: number,
  limit: number,
  signal?: AbortSignal,
) {
  return request<PaginatedResponse<T>>(
    `/${claimId}/${resource}?offset=${offset}&limit=${limit}`,
    signal,
  )
}

export function getClaimPayments(
  claimId: number,
  offset: number,
  limit: number,
  signal?: AbortSignal,
) {
  return history<PaymentRecord>(
    claimId, 'payments', offset, limit, signal,
  )
}

export function getClaimActivities(
  claimId: number,
  offset: number,
  limit: number,
  signal?: AbortSignal,
) {
  return history<ActivityRecord>(
    claimId, 'activities', offset, limit, signal,
  )
}

export function getClaimVersions(
  claimId: number,
  offset: number,
  limit: number,
  signal?: AbortSignal,
) {
  return history<ClaimVersion>(
    claimId, 'versions', offset, limit, signal,
  )
}
