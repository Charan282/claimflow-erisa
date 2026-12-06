export interface RecoveryTotals {
  claim_count: number
  billed_amount_cents: number
  expected_amount_cents: number
  recovered_amount_cents: number
  outstanding_amount_cents: number
  overpayment_amount_cents: number
  period_recovered_amount_cents: number
  payment_count: number
  period_payment_count: number
  recovery_percentage: string | null
}

export interface RecoveryGroup {
  key: string
  name: string
  totals: RecoveryTotals
}

export interface DashboardFilters {
  start_date: string
  end_date: string
  account_id: string
  payer_name: string
}

export interface DashboardData {
  as_of: string
  filters: {
    start_date: string
    end_date: string
    account_id: string | null
    payer_name: string | null
  }
  totals: RecoveryTotals
  current_month_recovered_amount_cents: number
  previous_month_recovered_amount_cents: number
  monthly_recovery: {
    month: string
    recovered_amount_cents: number
    payment_count: number
  }[]
  by_hospital: RecoveryGroup[]
  by_payer: RecoveryGroup[]
  status_distribution: {
    status: string
    claim_count: number
  }[]
  hospitals: RecoveryGroup[]
  payers: RecoveryGroup[]
}

export async function getDashboard(
  filters: DashboardFilters,
  signal?: AbortSignal,
): Promise<DashboardData> {
  const query = new URLSearchParams()

  for (const [key, value] of Object.entries(filters)) {
    if (value) query.set(key, value)
  }

  const response = await fetch(
    `/api/dashboard?${query.toString()}`,
    {
      credentials: 'same-origin',
      cache: 'no-store',
      signal,
      headers: {
        Accept: 'application/json',
      },
    },
  )

  if (!response.ok) {
    if (response.status === 401) {
      throw new Error(
        'Your session expired. Please sign in again.',
      )
    }

    if (response.status === 422) {
      throw new Error('Please check the reporting filters.')
    }

    throw new Error('Unable to load recovery analytics.')
  }

  return await response.json() as DashboardData
}
