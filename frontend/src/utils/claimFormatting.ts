const currency = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
})

export function money(cents: number) {
  return currency.format(cents / 100)
}

export function formatDate(value: string | null) {
  if (!value) return 'Not available'

  return new Date(
    `${value}T00:00:00`,
  ).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function formatTimestamp(value: string | null) {
  if (!value) return 'Not available'

  return new Date(value).toLocaleString('en-US')
}

export const WARNING_LABELS: Record<string, string> = {
  MISSING_PAYER:
    'Payer information is missing.',
  UNKNOWN_APPEAL_DEADLINE:
    'Denial receipt date is missing. Verify the appeal deadline.',
  INCONSISTENT_DENIAL_DATES:
    'Denial receipt date precedes the denial date. Verify the source dates.',
  INVALID_APPEAL_DEADLINE:
    'The appeal deadline could not be calculated.',
  PAID_STATUS_DISCREPANCY:
    'This claim is marked Paid but still has an outstanding balance.',
  OVERPAYMENT:
    'Recorded payments exceed the expected recovery.',
}
