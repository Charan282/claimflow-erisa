import {
  useCallback,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import type {
  ClaimDetail,
} from '../types/claimDetail'

import {
  CLAIM_STATUSES,
  ClaimOperationError,
  updateClaimStatus,
  reopenClaim,
  getStatusHistory,
} from '../services/claimOperations'

import type {
  ClaimStatus,
} from '../services/claimOperations'

import {
  useClaimResource,
} from '../hooks/useClaimResource'

import {
  formatTimestamp,
} from '../utils/claimFormatting'

interface Props {
  claim: ClaimDetail
  onChanged: () => void
  onRefresh: () => void
}

const PAGE_SIZE = 25

export default function ClaimLifecycle({
  claim,
  onChanged,
  onRefresh,
}: Props) {
  const [target, setTarget] =
    useState<ClaimStatus | ''>('')

  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(false)
  const [offset, setOffset] = useState(0)

  const submitting = useRef(false)

  const closed = claim.is_finally_denied
  const closing = target === 'Denied - Final'

  const loader = useCallback(
    (signal: AbortSignal) =>
      getStatusHistory(
        claim.claim_id,
        offset,
        PAGE_SIZE,
        signal,
      ),
    [claim.claim_id, offset],
  )

  const history = useClaimResource(loader)

  async function submit(event: FormEvent) {
    event.preventDefault()

    if (submitting.current || conflict) return

    if (!closed && !target) return

    if ((closed || closing) && !reason.trim()) {
      setError('A reason is required.')
      return
    }

    if (closing && !confirmed) {
      setError('Confirm that you intend to close this claim.')
      return
    }

    submitting.current = true
    setSaving(true)
    setError('')

    const revision = {
      expected_status: claim.status,
      expected_workflow_updated_at:
        claim.workflow_updated_at,
    }

    try {
      if (closed) {
        await reopenClaim(claim.claim_id, {
          ...revision,
          reason: reason.trim(),
        })
      } else if (target) {
        await updateClaimStatus(claim.claim_id, {
          ...revision,
          new_status: target,
          reason: reason.trim() || null,
        })
      }

      setTarget('')
      setReason('')
      setConfirmed(false)
      setOffset(0)

      history.retry()
      onChanged()
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : 'Unable to update claim status.',
      )

      if (
        failure instanceof ClaimOperationError
        && failure.status === 409
      ) {
        setConflict(true)
      }
    } finally {
      submitting.current = false
      setSaving(false)
    }
  }

  return (
    <>
      <section className="detail-panel">
        <h2>Claim workflow management</h2>

        <p>
          Current status: <strong>{claim.status}</strong>
        </p>

        <p className="detail-muted">
          Imported source status: {claim.source_status}
        </p>

        <form
          className="operation-form"
          onSubmit={(event) => void submit(event)}
        >
          {closed ? (
            <div className="detail-closed">
              This claim is closed by final denial.
              Reopening requires a documented reason.
            </div>
          ) : (
            <label>
              New workflow status
              <select
                required
                value={target}
                disabled={saving || conflict}
                onChange={(event) => {
                  setTarget(
                    event.target.value as ClaimStatus | '',
                  )
                  setConfirmed(false)
                }}
              >
                <option value="">Select a status</option>

                {CLAIM_STATUSES
                  .filter((status) => status !== claim.status)
                  .map((status) => (
                    <option key={status}>{status}</option>
                  ))}
              </select>
            </label>
          )}

          <label>
            {closed || closing
              ? 'Reason (required)'
              : 'Reason (optional)'}

            <textarea
              rows={4}
              required={closed || closing}
              maxLength={2000}
              disabled={saving}
              value={reason}
              onChange={(event) =>
                setReason(event.target.value)
              }
            />
          </label>

          {closing && !closed && (
            <div className="detail-warnings">
              <strong>Final denial closes this claim.</strong>

              <p>
                It will leave the actionable work queue.
                Payments and historical records are preserved.
              </p>

              <label className="operation-confirm">
                <input
                  type="checkbox"
                  required
                  checked={confirmed}
                  disabled={saving}
                  onChange={(event) =>
                    setConfirmed(event.target.checked)
                  }
                />
                I confirm the final denial.
              </label>
            </div>
          )}

          <p className="detail-muted">
            Changing workflow status does not create a payment
            or change the actual recovered amount.
          </p>

          {error && (
            <p className="operation-error" role="alert">
              {error}
            </p>
          )}

          <div className="operation-actions">
            <button
              type="submit"
              className={
                closing
                  ? 'operation-danger'
                  : 'operation-primary'
              }
              disabled={
                saving
                || conflict
                || (!closed && !target)
              }
            >
              {saving
                ? 'Saving…'
                : closed
                  ? 'Reopen claim'
                  : closing
                    ? 'Confirm final denial'
                    : 'Update status'}
            </button>

            {conflict && (
              <button
                type="button"
                className="queue-button"
                onClick={onRefresh}
              >
                Refresh claim
              </button>
            )}
          </div>
        </form>
      </section>

      <section className="detail-panel">
        <h2>Workflow audit history</h2>

        {history.loading ? (
          <p role="status">Loading workflow history…</p>
        ) : history.error ? (
          <div role="alert">
            <p>{history.error}</p>
            <button
              className="queue-button"
              onClick={history.retry}
            >
              Retry
            </button>
          </div>
        ) : !history.data?.items.length ? (
          <div className="detail-empty">
            No analyst workflow changes recorded.
          </div>
        ) : (
          <div className="detail-history">
            {history.data.items.map((item) => (
              <article
                key={item.audit_id}
                className="detail-history-item"
              >
                <div className="detail-record-heading">
                  <strong>
                    {item.previous_status}
                    {' → '}
                    {item.status}
                  </strong>
                  <span>
                    {formatTimestamp(item.created_at)}
                  </span>
                </div>

                <p className="detail-muted">
                  Analyst #{item.analyst_id}
                  {' · '}
                  {item.action.replaceAll('_', ' ')}
                </p>

                <p className="detail-activity-note">
                  {item.reason ?? 'No reason supplied.'}
                </p>
              </article>
            ))}
          </div>
        )}

        {history.data && !history.loading && !history.error && (
          <div className="queue-pagination">
            <span>{history.data.total} workflow changes</span>

            <button
              className="queue-button"
              disabled={offset === 0}
              onClick={() => {
                setOffset(Math.max(0, offset - PAGE_SIZE))
                history.retry()
              }}
            >
              Previous
            </button>

            <button
              className="queue-button"
              disabled={
                offset + PAGE_SIZE >= history.data.total
              }
              onClick={() => {
                setOffset(offset + PAGE_SIZE)
                history.retry()
              }}
            >
              Next
            </button>
          </div>
        )}
      </section>
    </>
  )
}
