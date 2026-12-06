import {
  useEffect,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import { getClaimQueue } from '../services/claims'

import type {
  QueueItem,
  QueueResponse,
  QueueSortMode,
} from '../types/claims'

import './ClaimsQueue.css'

const PAGE_SIZE = 25

const currency = new Intl.NumberFormat(
  'en-US',
  {
    style: 'currency',
    currency: 'USD',
  },
)

function money(cents: number): string {
  return currency.format(cents / 100)
}

function formatDate(value: string | null): string {
  if (!value) return 'Unknown'

  return new Date(
    `${value}T00:00:00`,
  ).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function deadlineLabel(item: QueueItem): string {
  const days = item.days_remaining

  if (days === null) return 'Needs verification'
  if (days === 0) return 'Due today'

  if (days < 0) {
    return `${Math.abs(days)}d overdue`
  }

  return `${days}d remaining`
}

const WARNING_LABELS: Record<string, string> = {
  MISSING_PAYER: 'Missing payer',
  UNKNOWN_APPEAL_DEADLINE: 'Unknown deadline',
  INVALID_APPEAL_DEADLINE: 'Invalid deadline',
  INCONSISTENT_DENIAL_DATES: 'Check denial dates',
  PAID_STATUS_DISCREPANCY: 'Paid status discrepancy',
}

interface ClaimsQueueProps {
  onOpenClaim: (claimId: number) => void
}

export default function ClaimsQueue({
  onOpenClaim,
}: ClaimsQueueProps) {
  const [data, setData] =
    useState<QueueResponse | null>(null)

  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [deadline, setDeadline] = useState('')
  const [sortBy, setSortBy] =
    useState<QueueSortMode>('priority')

  const [offset, setOffset] = useState(0)
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    getClaimQueue(
      {
        search,
        status,
        deadline_bucket: deadline,
        sort_by: sortBy,
        offset,
        limit: PAGE_SIZE,
      },
      controller.signal,
    )
      .then((result) => {
        if (controller.signal.aborted) return

        setData(result)
        setError('')
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return

        setError(
          failure instanceof Error
            ? failure.message
            : 'Unable to load claims.',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      })

    return () => controller.abort()
  }, [search, status, deadline, sortBy, offset, refresh])

  function reload() {
    setLoading(true)
    setError('')
    setRefresh((value) => value + 1)
  }

  function changeDeadline(value: string) {
    setDeadline(value)
    setOffset(0)
    reload()
  }

  function selectDeadlineMetric(value: string) {
    setSortBy('priority')
    setSearchInput('')
    setSearch('')
    setStatus('')
    changeDeadline(value)
  }

  function submitSearch(event: FormEvent) {
    event.preventDefault()
    setSearch(searchInput.trim())
    setOffset(0)
    reload()
  }

  function clearFilters() {
    setSortBy('priority')
    setSearchInput('')
    setSearch('')
    setStatus('')
    setDeadline('')
    setOffset(0)
    reload()
  }

  function selectOutstandingRecovery() {
    setSearchInput('')
    setSearch('')
    setStatus('')
    setDeadline('')
    setSortBy('outstanding')
    setOffset(0)
    reload()
  }

  const summary = data?.summary

  return (
    <div className="claims-queue">
      <div className="queue-heading">
        <div>
          <span className="queue-eyebrow">
            CLAIMS OPERATIONS
          </span>

          <h1>Today's work queue</h1>

          <p>
            {sortBy === 'priority'
              ? 'Prioritized by appeal deadlines and outstanding recovery.'
              : 'Sorted by highest outstanding balance. Review appeal deadlines before taking action.'}
          </p>
        </div>

        <button
          className="queue-button"
          onClick={reload}
          disabled={loading}
        >
          Refresh
        </button>
      </div>

      {summary && (
        <div className="queue-metrics">
          <button
            className="queue-metric"
            type="button"
            onClick={clearFilters}
          >
            <span>Eligible claims</span>
            <strong>{summary.eligible_claims}</strong>
            <small>All eligible claims</small>
          </button>

          <button
            type="button"
            className={`queue-metric ${
              sortBy === 'outstanding' ? 'queue-metric-active' : ''
            }`}
            aria-pressed={sortBy === 'outstanding'}
            onClick={selectOutstandingRecovery}
          >
            <span>Outstanding recovery</span>
            <strong className="queue-money">
              {money(summary.outstanding_amount_cents)}
            </strong>
            <small>View highest balances →</small>
          </button>

          <button
            className="queue-metric"
            onClick={() => selectDeadlineMetric('overdue')}
          >
            <span>Overdue</span>
            <strong className="queue-danger">
              {summary.overdue}
            </strong>
            <small>Past appeal deadline</small>
          </button>

          <button
            className="queue-metric"
            onClick={() => selectDeadlineMetric('due_today')}
          >
            <span>Due today</span>
            <strong className="queue-warning">
              {summary.due_today}
            </strong>
            <small>Immediate attention</small>
          </button>

          <button
            className="queue-metric"
            onClick={() => selectDeadlineMetric('due_soon')}
          >
            <span>Due in 1–7 days</span>
            <strong className="queue-warning">
              {summary.due_soon}
            </strong>
            <small>Upcoming deadlines</small>
          </button>

          <button
            className="queue-metric"
            onClick={() => selectDeadlineMetric('unknown')}
          >
            <span>Deadline review</span>
            <strong>{summary.unknown}</strong>
            <small>Requires investigation</small>
          </button>
        </div>
      )}

      {summary &&
        summary.paid_status_discrepancies > 0 && (
          <div className="queue-alert">
            <strong>Financial discrepancy:</strong>{' '}
            {summary.paid_status_discrepancies}{' '}
            claim(s) marked Paid still have an
            outstanding balance.

            <button
              className="queue-text-button"
              onClick={() => {
                setSearchInput('')
                setSearch('')
                setSortBy('priority')
                setStatus('Paid')
                setDeadline('')
                setOffset(0)
                reload()
              }}
            >
              Review claims
            </button>
          </div>
        )}

      <section className="queue-panel">
        <form
          className="queue-filters"
          onSubmit={submitSearch}
        >
          <label className="queue-field queue-search">
            <span>Search</span>

            <input
              value={searchInput}
              maxLength={200}
              placeholder="Claim, hospital or payer..."
              onChange={(event) =>
                setSearchInput(event.target.value)
              }
            />
          </label>

          <label className="queue-field">
            <span>Workflow status</span>

            <select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value)
                setOffset(0)
                reload()
              }}
            >
              <option value="">All statuses</option>
              <option value="New">New</option>
              <option value="In Review">In Review</option>
              <option value="Appealed">Appealed</option>
              <option value="Paid">Paid discrepancy</option>
            </select>
          </label>

          <label className="queue-field">
            <span>Appeal deadline</span>

            <select
              value={deadline}
              onChange={(event) =>
                changeDeadline(event.target.value)
              }
            >
              <option value="">All deadlines</option>
              <option value="overdue">Overdue</option>
              <option value="due_today">Due today</option>
              <option value="due_soon">Due in 1–7 days</option>
              <option value="due_later">Due in 8–30 days</option>
              <option value="future">After 30 days</option>
              <option value="unknown">Needs verification</option>
            </select>
          </label>

          <button
            className="queue-button queue-primary"
            type="submit"
          >
            Search
          </button>

          <button
            className="queue-button"
            type="button"
            onClick={clearFilters}
          >
            Clear
          </button>
        </form>

        <div className="queue-table-heading">
          <h2>
            {sortBy === 'priority'
              ? 'Prioritized claims'
              : 'Claims by outstanding recovery'}
          </h2>

          {data && !loading && !error && (
            <span>
              {data.total} matching claims
              {' · '}
              As of {formatDate(data.as_of)}
            </span>
          )}
        </div>

        {loading ? (
          <p role="status" className="queue-message">
            Loading claims…
          </p>
        ) : error ? (
          <div className="queue-error" role="alert">
            <p>{error}</p>
            <button
              className="queue-button"
              onClick={reload}
            >
              Retry
            </button>
          </div>
        ) : !data?.items.length ? (
          <div className="queue-message">
            No eligible claims match your filters.
          </div>
        ) : (
          <div className="queue-table-wrapper">
            <table className="queue-table">
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Claim / Hospital</th>
                  <th>Payer</th>
                  <th>Status</th>
                  <th>Appeal deadline</th>
                  <th>Expected</th>
                  <th>Recovered</th>
                  <th
                    aria-sort={
                      sortBy === 'outstanding'
                        ? 'descending'
                        : 'none'
                    }
                  >
                    Outstanding
                    {sortBy === 'outstanding' ? ' ↓' : ''}
                  </th>
                  <th>Follow-up</th>
                </tr>
              </thead>

              <tbody>
                {data.items.map((claim, index) => (
                  <tr key={claim.claim_id}>
                    <td>{data.offset + index + 1}</td>

                    <td>
                      <button
                        className="claim-link"
                        onClick={() =>
                          onOpenClaim(claim.claim_id)
                        }
                      >
                        {claim.claim_number}
                      </button>

                      <small>{claim.hospital_name}</small>

                      {claim.warnings.map((warning) => (
                        <span
                          key={warning}
                          className="queue-row-warning"
                        >
                          {WARNING_LABELS[warning] ?? warning}
                        </span>
                      ))}
                    </td>

                    <td>
                      {claim.payer_name ?? 'Unknown'}
                    </td>

                    <td>
                      <span className="queue-status">
                        {claim.status}
                      </span>
                    </td>

                    <td>
                      <span
                        className={
                          `queue-deadline ${claim.deadline_bucket}`
                        }
                      >
                        {deadlineLabel(claim)}
                      </span>

                      <small>
                        {formatDate(claim.appeal_deadline)}
                      </small>
                    </td>

                    <td className="queue-numeric">
                      {money(claim.expected_amount_cents)}
                    </td>

                    <td className="queue-numeric queue-recovered">
                      {money(claim.recovered_amount_cents)}
                    </td>

                    <td className="queue-numeric">
                      <strong>
                        {money(claim.outstanding_amount_cents)}
                      </strong>
                    </td>

                    <td>
                      {claim.next_follow_up
                        ? formatDate(claim.next_follow_up)
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && !error && !loading && (
          <div className="queue-pagination">
            <span>
              {data.total === 0
                ? '0 claims'
                : `${data.offset + 1}–${Math.min(
                    data.offset + data.items.length,
                    data.total,
                  )} of ${data.total}`}
            </span>

            <button
              className="queue-button"
              disabled={offset === 0}
              onClick={() => {
                setOffset(
                  Math.max(0, offset - PAGE_SIZE),
                )
                reload()
              }}
            >
              Previous
            </button>

            <button
              className="queue-button"
              disabled={
                offset + PAGE_SIZE >= data.total
              }
              onClick={() => {
                setOffset(offset + PAGE_SIZE)
                reload()
              }}
            >
              Next
            </button>
          </div>
        )}
      </section>
    </div>
  )
}
