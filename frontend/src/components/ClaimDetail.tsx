import {
  useCallback,
  useState,
} from 'react'

import type { ReactNode } from 'react'

import {
  getClaimDetail,
  getClaimPayments,
  getClaimActivities,
  getClaimVersions,
} from '../services/claimDetail'

import type {
  ClaimDetail as ClaimDetailData,
  PaginatedResponse,
} from '../types/claimDetail'

import { useClaimResource } from '../hooks/useClaimResource'

import {
  money,
  formatDate,
  formatTimestamp,
  WARNING_LABELS,
} from '../utils/claimFormatting'

import './ClaimDetail.css'

type DetailTab =
  | 'overview'
  | 'payments'
  | 'activities'
  | 'versions'

const PAGE_SIZE = 25

interface ClaimDetailProps {
  claimId: number
  onBack: () => void
}

function Field({
  label,
  value,
}: {
  label: string
  value: ReactNode
}) {
  return (
    <div className="detail-field">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}

function ErrorMessage({
  message,
  retry,
}: {
  message: string
  retry: () => void
}) {
  return (
    <div className="queue-error" role="alert">
      <p>{message}</p>

      <button
        className="queue-button"
        onClick={retry}
      >
        Retry
      </button>
    </div>
  )
}

function Overview({
  claim,
}: {
  claim: ClaimDetailData
}) {
  return (
    <>
      <section className="detail-panel">
        <h2>Claim information</h2>

        <div className="detail-fields">
          <Field label="Hospital" value={claim.hospital_name} />
          <Field label="Account ID" value={claim.account_id} />
          <Field label="Patient reference" value={claim.patient_ref} />
          <Field label="Payer" value={claim.payer_name ?? 'Unknown'} />
          <Field label="Date of service" value={formatDate(claim.date_of_service)} />
          <Field label="Billed amount" value={money(claim.billed_amount_cents)} />
          <Field label="Workflow status" value={claim.status} />
          <Field label="Imported status" value={claim.source_status} />
        </div>
      </section>

      <section className="detail-panel">
        <h2>Denial and appeal information</h2>

        <div className="detail-fields">
          <Field label="Denial date" value={formatDate(claim.denial_date)} />
          <Field label="Denial received" value={formatDate(claim.denial_received_date)} />
          <Field
            label="Appeal deadline"
            value={
              claim.deadline_requires_review
                ? 'Needs verification'
                : formatDate(claim.appeal_deadline)
            }
          />
          <Field label="Next follow-up" value={formatDate(claim.next_follow_up)} />
        </div>

        <div className="detail-note">
          <strong>Denial reason</strong>
          <p>{claim.denial_reason}</p>
        </div>
      </section>

      <section className="detail-panel">
        <h2>Record provenance</h2>

        <div className="detail-fields">
          <Field label="Source version timestamp" value={formatTimestamp(claim.source_created_at)} />
          <Field label="Workflow last updated" value={formatTimestamp(claim.workflow_updated_at)} />
          <Field label="Record created" value={formatTimestamp(claim.created_at)} />
          <Field label="Record updated" value={formatTimestamp(claim.updated_at)} />
        </div>
      </section>
    </>
  )
}

interface HistoryProps<T extends { id: number }> {
  claimId: number
  loader: (
    claimId: number,
    offset: number,
    limit: number,
    signal?: AbortSignal,
  ) => Promise<PaginatedResponse<T>>
  title: string
  emptyMessage: string
  renderItem: (item: T) => ReactNode
}

function History<T extends { id: number }>({
  claimId,
  loader,
  title,
  emptyMessage,
  renderItem,
}: HistoryProps<T>) {
  const [offset, setOffset] = useState(0)

  const load = useCallback(
    (signal: AbortSignal) => loader(
      claimId,
      offset,
      PAGE_SIZE,
      signal,
    ),
    [claimId, loader, offset],
  )

  const {
    data,
    loading,
    error,
    retry,
  } = useClaimResource(load)

  return (
    <section className="detail-panel">
      <h2>{title}</h2>

      {loading ? (
        <p role="status">Loading history…</p>
      ) : error ? (
        <ErrorMessage message={error} retry={retry} />
      ) : !data?.items.length ? (
        <div className="detail-empty">
          {emptyMessage}
        </div>
      ) : (
        <div className="detail-history">
          {data.items.map((item) => (
            <article
              className="detail-history-item"
              key={item.id}
            >
              {renderItem(item)}
            </article>
          ))}
        </div>
      )}

      {data && !loading && !error && (
        <div className="queue-pagination">
          <span>
            {data.total} total records
          </span>

          <button
            className="queue-button"
            disabled={offset === 0}
            onClick={() => {
              setOffset(Math.max(0, offset - PAGE_SIZE))
              retry()
            }}
          >
            Previous
          </button>

          <button
            className="queue-button"
            disabled={offset + PAGE_SIZE >= data.total}
            onClick={() => {
              setOffset(offset + PAGE_SIZE)
              retry()
            }}
          >
            Next
          </button>
        </div>
      )}
    </section>
  )
}

export default function ClaimDetail({
  claimId,
  onBack,
}: ClaimDetailProps) {
  const [tab, setTab] = useState<DetailTab>('overview')

  const loader = useCallback(
    (signal: AbortSignal) =>
      getClaimDetail(claimId, signal),
    [claimId],
  )

  const {
    data: claim,
    loading,
    error,
    retry,
  } = useClaimResource(loader)

  const financial = claim?.financial

  const percentage = financial?.recovery_percentage

  const progress = percentage == null
    ? 0
    : Math.max(0, Math.min(100, Number(percentage)))

  const tabs: {
    value: DetailTab
    label: string
  }[] = [
    { value: 'overview', label: 'Overview' },
    {
      value: 'payments',
      label: `Payments (${financial?.payment_count ?? 0})`,
    },
    {
      value: 'activities',
      label: `Activities (${claim?.activity_count ?? 0})`,
    },
    {
      value: 'versions',
      label: `Versions (${claim?.version_count ?? 0})`,
    },
  ]

  return (
    <div className="claim-detail">
      <button
        className="claim-link detail-back"
        onClick={onBack}
      >
        ← Back to claims
      </button>

      {loading ? (
        <div className="detail-panel" role="status">
          Loading claim details…
        </div>
      ) : error ? (
        <ErrorMessage message={error} retry={retry} />
      ) : claim && financial ? (
        <>
          <div className="detail-heading">
            <div>
              <span className="queue-eyebrow">
                CLAIM WORKSPACE
              </span>

              <h1>Claim #{claim.claim_number}</h1>

              <p>
                {claim.hospital_name}
                {' · '}
                {claim.payer_name ?? 'Unknown payer'}
              </p>

              <small>Internal ID: {claim.claim_id}</small>
            </div>

            <div className="detail-heading-actions">
              <span className="queue-status">
                {claim.status}
              </span>

              <button
                className="queue-button"
                onClick={retry}
              >
                Refresh
              </button>
            </div>
          </div>

          {claim.is_finally_denied && (
            <div className="detail-closed">
              This claim is closed by final denial.
              Historical records remain available.
            </div>
          )}

          {claim.warnings.length > 0 && (
            <div className="detail-warnings" role="status">
              <strong>Requires review</strong>

              <ul>
                {claim.warnings.map((warning) => (
                  <li key={warning}>
                    {WARNING_LABELS[warning] ?? warning}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <section className="detail-panel">
            <div className="detail-metrics">
              <Field
                label="Expected recovery"
                value={money(financial.expected_amount_cents)}
              />

              <Field
                label="Actual recovered"
                value={money(financial.recovered_amount_cents)}
              />

              <Field
                label="Outstanding recovery"
                value={money(financial.outstanding_amount_cents)}
              />
            </div>

            <div className="detail-progress-label">
              <strong>Recovery progress</strong>

              <span>
                {percentage == null
                  ? 'Not applicable'
                  : `${percentage}%`}
              </span>
            </div>

            {percentage != null && (
              <progress
                className="detail-progress"
                value={progress}
                max={100}
                aria-label="Recovery progress"
              />
            )}

            {financial.overpayment_amount_cents > 0 && (
              <p>
                Overpayment:{' '}
                {money(financial.overpayment_amount_cents)}
              </p>
            )}

            <p className="detail-muted">
              Recovery reflects recorded payments,
              not payment promises or workflow status.
            </p>
          </section>

          <nav
            className="detail-tabs"
            aria-label="Claim detail sections"
          >
            {tabs.map((item) => (
              <button
                key={item.value}
                className={tab === item.value ? 'active' : ''}
                aria-pressed={tab === item.value}
                onClick={() => setTab(item.value)}
              >
                {item.label}
              </button>
            ))}
          </nav>

          {tab === 'overview' && (
            <Overview claim={claim} />
          )}

          {tab === 'payments' && (
            <History
              key="payments"
              claimId={claimId}
              loader={getClaimPayments}
              title="Payment history"
              emptyMessage="No recorded payments for this claim."
              renderItem={(payment) => (
                <>
                  <div className="detail-record-heading">
                    <strong>{money(payment.amount_cents)}</strong>
                    <span>{formatDate(payment.payment_date)}</span>
                  </div>

                  <div className="detail-fields">
                    <Field label="Payment reference" value={payment.reference} />
                    <Field label="Import run" value={`#${payment.import_run_id}`} />
                    <Field label="Recorded at" value={formatTimestamp(payment.created_at)} />
                  </div>
                </>
              )}
            />
          )}

          {tab === 'activities' && (
            <History
              key="activities"
              claimId={claimId}
              loader={getClaimActivities}
              title="Activity history"
              emptyMessage="No activities recorded for this claim."
              renderItem={(activity) => (
                <>
                  <div className="detail-record-heading">
                    <strong>{activity.activity_type}</strong>
                    <span>{formatDate(activity.activity_date)}</span>
                  </div>

                  <p className="detail-muted">
                    {activity.author_name}
                    {' · '}
                    {activity.is_imported
                      ? 'Imported activity'
                      : 'Analyst activity'}
                  </p>

                  <p className="detail-activity-note">
                    {activity.note}
                  </p>

                  <small className="detail-muted">
                    Reported communication — not verified payment evidence.
                  </small>

                  {activity.corrections.map((correction) => (
                    <details
                      key={correction.id}
                      className="detail-correction"
                    >
                      <summary>
                        Correction · {formatTimestamp(correction.corrected_at)}
                      </summary>

                      <p>Reason: {correction.reason}</p>
                      <p>Analyst ID: {correction.corrected_by}</p>

                      <strong>Previous values</strong>
                      <pre>{JSON.stringify(correction.previous_values, null, 2)}</pre>

                      <strong>Corrected values</strong>
                      <pre>{JSON.stringify(correction.corrected_values, null, 2)}</pre>
                    </details>
                  ))}
                </>
              )}
            />
          )}

          {tab === 'versions' && (
            <History
              key="versions"
              claimId={claimId}
              loader={getClaimVersions}
              title="Imported claim versions"
              emptyMessage="No imported versions available."
              renderItem={(version) => (
                <>
                  <div className="detail-record-heading">
                    <strong>
                      {version.is_current
                        ? 'Current source version'
                        : 'Historical source version'}
                    </strong>

                    <span>
                      {formatTimestamp(version.source_created_at)}
                    </span>
                  </div>

                  <p className="detail-muted">
                    Import run #{version.import_run_id}
                    {' · '}
                    Imported {formatTimestamp(version.imported_at)}
                  </p>

                  <details className="detail-snapshot">
                    <summary>View source snapshot</summary>

                    <dl className="detail-snapshot-fields">
                      {Object.entries(version.snapshot).map(
                        ([name, value]) => (
                          <div key={name}>
                            <dt>{name.replaceAll('_', ' ')}</dt>
                            <dd>
                              {value == null
                                ? 'Not available'
                                : typeof value === 'object'
                                  ? JSON.stringify(value)
                                  : String(value)}
                            </dd>
                          </div>
                        ),
                      )}
                    </dl>
                  </details>
                </>
              )}
            />
          )}
        </>
      ) : null}
    </div>
  )
}
