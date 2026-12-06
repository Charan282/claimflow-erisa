import {
  useCallback,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import {
  getDashboard,
} from '../services/dashboard'

import type {
  DashboardFilters,
  RecoveryGroup,
  DashboardData,
} from '../services/dashboard'

import {
  useClaimResource,
} from '../hooks/useClaimResource'

import {
  money,
  formatDate,
} from '../utils/claimFormatting'

import AIPanel from './AIPanel'
import { generateDashboardNarrative } from '../services/ai'

import './RecoveryDashboard.css'

const EMPTY_FILTERS: DashboardFilters = {
  start_date: '',
  end_date: '',
  account_id: '',
  payer_name: '',
}

function Metric({
  label,
  value,
  description,
  positive = false,
}: {
  label: string
  value: string
  description: string
  positive?: boolean
}) {
  return (
    <article className="analytics-metric">
      <span>{label}</span>
      <strong className={positive ? 'analytics-positive' : ''}>
        {value}
      </strong>
      <small>{description}</small>
    </article>
  )
}

function RecoveryTable({
  title,
  groups,
}: {
  title: string
  groups: RecoveryGroup[]
}) {
  return (
    <section className="analytics-panel">
      <h2>{title}</h2>

      {!groups.length ? (
        <p className="analytics-muted">
          No matching claims.
        </p>
      ) : (
        <div className="analytics-table-wrap">
          <table className="analytics-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Claims</th>
                <th scope="col">Expected</th>
                <th scope="col">Lifetime recovered</th>
                <th scope="col">Period recovered</th>
                <th scope="col">Outstanding</th>
                <th scope="col">Recovery rate</th>
              </tr>
            </thead>

            <tbody>
              {groups.map((group) => (
                <tr key={group.key}>
                  <th scope="row">{group.name}</th>
                  <td>{group.totals.claim_count}</td>
                  <td>
                    {money(group.totals.expected_amount_cents)}
                  </td>
                  <td className="analytics-positive">
                    {money(group.totals.recovered_amount_cents)}
                  </td>
                  <td>
                    {money(group.totals.period_recovered_amount_cents)}
                  </td>
                  <td>
                    {money(group.totals.outstanding_amount_cents)}
                  </td>
                  <td>
                    {group.totals.recovery_percentage === null
                      ? 'N/A'
                      : `${group.totals.recovery_percentage}%`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function MonthlyChart({
  data,
}: {
  data: DashboardData['monthly_recovery']
}) {
  const maximum = Math.max(
    1,
    ...data.map((item) => item.recovered_amount_cents),
  )

  const hasPayments = data.some(
    (item) => item.recovered_amount_cents > 0,
  )

  return (
    <section className="analytics-panel">
      <h2>Recovery over time</h2>

      <p className="analytics-muted">
        Actual payments grouped by calendar month.
      </p>

      {!hasPayments && (
        <p role="status">
          No recorded payments in the selected period.
        </p>
      )}

      <div className="analytics-chart-scroll">
        <div
          className="analytics-monthly-chart"
          style={{
            minWidth: Math.max(420, data.length * 64),
          }}
        >
          {data.map((item) => (
            <div
              className="analytics-month"
              key={item.month}
            >
              <div className="analytics-bar-track">
                <div
                  className="analytics-bar"
                  style={{
                    height: `${
                      item.recovered_amount_cents / maximum * 100
                    }%`,
                  }}
                  title={`${item.month}: ${money(
                    item.recovered_amount_cents,
                  )}`}
                />
              </div>

              <span>{item.month}</span>
              <small>
                {money(item.recovered_amount_cents)}
              </small>
            </div>
          ))}
        </div>
      </div>

      <details className="analytics-data-details">
        <summary>View monthly payment data</summary>

        <table className="analytics-table">
          <thead>
            <tr>
              <th scope="col">Month</th>
              <th scope="col">Payments</th>
              <th scope="col">Actual recovery</th>
            </tr>
          </thead>

          <tbody>
            {data.map((item) => (
              <tr key={item.month}>
                <th scope="row">{item.month}</th>
                <td>{item.payment_count}</td>
                <td>{money(item.recovered_amount_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

export default function RecoveryDashboard() {
  const [draft, setDraft] =
    useState<DashboardFilters>(EMPTY_FILTERS)

  const [filters, setFilters] =
    useState<DashboardFilters>(EMPTY_FILTERS)

  const loader = useCallback(
    (signal: AbortSignal) =>
      getDashboard(filters, signal),
    [filters],
  )

  const resource = useClaimResource(loader)
  const data = resource.data
  const totals = data?.totals

  function applyFilters(event: FormEvent) {
    event.preventDefault()
    setFilters({ ...draft })
    resource.retry()
  }

  function resetFilters() {
    setDraft({ ...EMPTY_FILTERS })
    setFilters({ ...EMPTY_FILTERS })
    resource.retry()
  }

  const progress = totals?.recovery_percentage == null
    ? 0
    : Math.min(
        100,
        Math.max(0, Number(totals.recovery_percentage)),
      )

  return (
    <div className="analytics-page">
      <header className="analytics-heading">
        <div>
          <span className="analytics-eyebrow">
            RECOVERY INTELLIGENCE
          </span>
          <h1>Recovery dashboard</h1>
          <p>
            Monitor actual collections and outstanding recovery.
          </p>
        </div>

        <button
          className="queue-button"
          onClick={resource.retry}
          disabled={resource.loading}
        >
          Refresh dashboard
        </button>
      </header>

      <form
        className="analytics-filters"
        onSubmit={applyFilters}
      >
        <label>
          Payment period start (optional)
          <input
            type="date"
            value={draft.start_date}
            max={draft.end_date || undefined}
            onChange={(event) => setDraft({
              ...draft,
              start_date: event.target.value,
            })}
          />
        </label>

        <label>
          Payment period end (optional)
          <input
            type="date"
            value={draft.end_date}
            min={draft.start_date || undefined}
            onChange={(event) => setDraft({
              ...draft,
              end_date: event.target.value,
            })}
          />
        </label>

        <label>
          Hospital
          <select
            value={draft.account_id}
            onChange={(event) => setDraft({
              ...draft,
              account_id: event.target.value,
            })}
          >
            <option value="">All hospitals</option>
            {data?.hospitals.map((group) => (
              <option key={group.key} value={group.key}>
                {group.name}
              </option>
            ))}
          </select>
        </label>

        <label>
          Payer
          <select
            value={draft.payer_name}
            onChange={(event) => setDraft({
              ...draft,
              payer_name: event.target.value,
            })}
          >
            <option value="">All payers</option>
            {data?.payers.map((group) => (
              <option key={group.key} value={group.key}>
                {group.name}
              </option>
            ))}
          </select>
        </label>

        <div className="analytics-filter-actions">
          <button
            className="operation-primary"
            disabled={resource.loading}
            type="submit"
          >
            Apply filters
          </button>

          <button
            className="queue-button"
            type="button"
            disabled={resource.loading}
            onClick={resetFilters}
          >
            Reset
          </button>
        </div>
      </form>

      <p className="analytics-filter-help">
        Select Apply filters to update the report.
        Blank dates use the server's default reporting period.
        Financial results and AI analysis use the applied
        filters shown below. Reporting dates follow UTC.
      </p>

      {resource.loading ? (
        <section className="analytics-panel" role="status">
          Loading recovery analytics…
        </section>
      ) : resource.error ? (
        <section className="analytics-panel" role="alert">
          <p>{resource.error}</p>
          <button
            className="queue-button"
            onClick={resource.retry}
          >
            Retry
          </button>
        </section>
      ) : data && totals ? (
        <>
          <div className="analytics-context">
            <span>
              Reporting date (UTC): {formatDate(data.as_of)}
            </span>
            <span>
              Applied payment period: {formatDate(data.filters.start_date)}
              {' – '}
              {formatDate(data.filters.end_date)}
            </span>
          </div>

          <section className="analytics-metrics">
            <Metric
              label="Lifetime actual recovery"
              value={money(totals.recovered_amount_cents)}
              description={`${totals.payment_count} validated payments`}
              positive
            />

            <Metric
              label="Outstanding recovery"
              value={money(totals.outstanding_amount_cents)}
              description="Includes closed claims"
            />

            <Metric
              label="Expected recovery"
              value={money(totals.expected_amount_cents)}
              description={`${totals.claim_count} matching claims`}
            />

            <Metric
              label="Lifetime recovery rate"
              value={
                totals.recovery_percentage === null
                  ? 'N/A'
                  : `${totals.recovery_percentage}%`
              }
              description="Actual recovery / expected recovery"
            />

            <Metric
              label="Recovered this month"
              value={money(
                data.current_month_recovered_amount_cents,
              )}
              description="Current calendar month to date"
              positive
            />

            <Metric
              label="Previous month recovery"
              value={money(
                data.previous_month_recovered_amount_cents,
              )}
              description="Previous full calendar month"
            />

            <Metric
              label="Selected period recovery"
              value={money(totals.period_recovered_amount_cents)}
              description={`${totals.period_payment_count} payments in period`}
              positive
            />

            <Metric
              label="Overpayments"
              value={money(totals.overpayment_amount_cents)}
              description="Recovery above claim-level expectations"
            />
          </section>

          <section className="analytics-panel">
            <h2>Lifetime recovery progress</h2>

            <div
              className="analytics-progress"
              role="progressbar"
              aria-label="Lifetime recovery progress"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div style={{ width: `${progress}%` }} />
            </div>

            <p className="analytics-muted">
              {totals.recovery_percentage ?? 'N/A'}%
              {' of expected recovery collected.'}
              {' Total billed: '}
              {money(totals.billed_amount_cents)}.
            </p>
          </section>

          <AIPanel
            key={JSON.stringify(data.filters)}
            title="Recovery intelligence"
            description="Analyze recovery performance, payment trends, hospital and payer results, and management priorities using the applied report filters."
            generate={(signal) =>
              generateDashboardNarrative(
                {
                  start_date: data.filters.start_date,
                  end_date: data.filters.end_date,
                  account_id: data.filters.account_id,
                  payer_name: data.filters.payer_name,
                },
                signal,
              )
            }
          />

          <MonthlyChart data={data.monthly_recovery} />

          <section className="analytics-panel">
            <h2>Claim workflow distribution</h2>

            <div className="analytics-status-list">
              {data.status_distribution.map((item) => (
                <div
                  className="analytics-status-row"
                  key={item.status}
                >
                  <span>{item.status}</span>

                  <div className="analytics-status-track">
                    <div
                      style={{
                        width: `${
                          item.claim_count
                          / Math.max(1, totals.claim_count)
                          * 100
                        }%`,
                      }}
                    />
                  </div>

                  <strong>{item.claim_count}</strong>
                </div>
              ))}
            </div>
          </section>

          <RecoveryTable
            title="Recovery by hospital"
            groups={data.by_hospital}
          />

          <RecoveryTable
            title="Recovery by payer"
            groups={data.by_payer}
          />

          <p className="analytics-footnote">
            All recovery figures are based on validated payment
            records. Payer statements and workflow statuses do
            not constitute actual collections. Date filters
            affect period analytics, not lifetime balances or
            the current and previous calendar-month metrics.
          </p>
        </>
      ) : null}
    </div>
  )
}
