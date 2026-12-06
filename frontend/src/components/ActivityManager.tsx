import {
  useCallback,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import {
  ACTIVITY_TYPES,
  ClaimOperationError,
  createActivity,
  correctActivity,
} from '../services/claimOperations'

import type {
  ActivityInput,
  ActivityType,
} from '../services/claimOperations'

import type {
  ActivityRecord,
} from '../types/claimDetail'

import {
  getClaimActivities,
} from '../services/claimDetail'

import {
  useClaimResource,
} from '../hooks/useClaimResource'

import {
  formatDate,
  formatTimestamp,
} from '../utils/claimFormatting'

const PAGE_SIZE = 25

function today() {
  return new Date().toISOString().slice(0, 10)
}

function emptyActivity(): ActivityInput {
  return {
    activity_date: today(),
    activity_type: 'Call',
    note: '',
  }
}

function effectiveActivity(
  activity: ActivityRecord,
): ActivityInput {
  const values: Record<string, unknown> = {
    activity_date: activity.activity_date,
    activity_type: activity.activity_type,
    note: activity.note,
  }

  for (const correction of activity.corrections) {
    Object.assign(values, correction.corrected_values)
  }

  const type = values.activity_type as ActivityType

  return {
    activity_date: String(values.activity_date),
    activity_type: ACTIVITY_TYPES.includes(type)
      ? type
      : 'Note',
    note: String(values.note),
  }
}

interface Props {
  claimId: number
  onChanged: () => void
}

export default function ActivityManager({
  claimId,
  onChanged,
}: Props) {
  const [offset, setOffset] = useState(0)
  const [showForm, setShowForm] = useState(false)
  const [editing, setEditing] =
    useState<ActivityRecord | null>(null)

  const [form, setForm] =
    useState<ActivityInput>(emptyActivity)

  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [conflict, setConflict] = useState(false)

  const submitting = useRef(false)

  const loader = useCallback(
    (signal: AbortSignal) =>
      getClaimActivities(
        claimId,
        offset,
        PAGE_SIZE,
        signal,
      ),
    [claimId, offset],
  )

  const resource = useClaimResource(loader)

  function startNew() {
    setEditing(null)
    setForm(emptyActivity())
    setReason('')
    setError('')
    setSuccess('')
    setConflict(false)
    setShowForm(true)
  }

  function startCorrection(activity: ActivityRecord) {
    setEditing(activity)
    setForm(effectiveActivity(activity))
    setReason('')
    setError('')
    setSuccess('')
    setConflict(false)
    setShowForm(true)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()

    if (submitting.current || conflict) return

    if (!form.note.trim()) {
      setError('Activity notes are required.')
      return
    }

    if (editing && !reason.trim()) {
      setError('A correction reason is required.')
      return
    }

    submitting.current = true
    setSaving(true)
    setError('')
    setSuccess('')

    try {
      const payload = {
        ...form,
        note: form.note.trim(),
      }

      if (editing) {
        const latest = editing.corrections.at(-1)

        await correctActivity(
          claimId,
          editing.id,
          {
            ...payload,
            reason: reason.trim(),
            expected_correction_id: latest?.id ?? null,
          },
        )

        setSuccess('Correction saved. Original record preserved.')
      } else {
        await createActivity(claimId, payload)
        setSuccess('Activity recorded successfully.')
      }

      setShowForm(false)
      setEditing(null)
      setForm(emptyActivity())
      setReason('')
      setOffset(0)

      resource.retry()
      onChanged()
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : 'Unable to save activity.',
      )

      if (
        failure instanceof ClaimOperationError
        && failure.status === 409
      ) {
        setConflict(true)
        resource.retry()
      }
    } finally {
      submitting.current = false
      setSaving(false)
    }
  }

  return (
    <section className="detail-panel">
      <div className="operation-heading">
        <h2>Activity history</h2>

        <button
          className="operation-primary"
          disabled={saving || showForm}
          onClick={startNew}
        >
          + Log activity
        </button>
      </div>

      {success && (
        <p className="operation-success" role="status">
          {success}
        </p>
      )}

      {showForm && (
        <form
          className="operation-form"
          onSubmit={(event) => void submit(event)}
        >
          <h3>
            {editing ? 'Correct activity' : 'Record activity'}
          </h3>

          <div className="operation-fields">
            <label>
              Activity type
              <select
                value={form.activity_type}
                disabled={saving}
                onChange={(event) => setForm({
                  ...form,
                  activity_type:
                    event.target.value as ActivityType,
                })}
              >
                {ACTIVITY_TYPES.map((type) => (
                  <option key={type}>{type}</option>
                ))}
              </select>
            </label>

            <label>
              Activity date
              <input
                type="date"
                required
                max={today()}
                value={form.activity_date}
                disabled={saving}
                onChange={(event) => setForm({
                  ...form,
                  activity_date: event.target.value,
                })}
              />
            </label>
          </div>

          <label>
            Communication notes
            <textarea
              required
              rows={5}
              maxLength={10000}
              disabled={saving}
              value={form.note}
              onChange={(event) => setForm({
                ...form,
                note: event.target.value,
              })}
            />
          </label>

          {editing && (
            <label>
              Reason for correction
              <textarea
                required
                rows={3}
                maxLength={2000}
                disabled={saving}
                value={reason}
                onChange={(event) =>
                  setReason(event.target.value)
                }
              />
            </label>
          )}

          <p className="detail-muted">
            Analyst attribution is assigned automatically.
            Payer statements are not verified payment evidence.
          </p>

          {error && (
            <p className="operation-error" role="alert">
              {error}
            </p>
          )}

          {conflict && (
            <p className="detail-muted">
              Copy any unsaved notes you need, cancel this
              form, and reopen the latest activity to correct it.
            </p>
          )}

          <div className="operation-actions">
            <button
              className="operation-primary"
              disabled={saving || conflict}
              type="submit"
            >
              {saving
                ? 'Saving…'
                : editing
                  ? 'Save correction'
                  : 'Save activity'}
            </button>

            <button
              className="queue-button"
              type="button"
              disabled={saving}
              onClick={() => setShowForm(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {resource.loading ? (
        <p role="status">Loading activities…</p>
      ) : resource.error ? (
        <div role="alert">
          <p>{resource.error}</p>
          <button
            className="queue-button"
            onClick={resource.retry}
          >
            Retry
          </button>
        </div>
      ) : !resource.data?.items.length ? (
        <div className="detail-empty">
          No activities recorded for this claim.
        </div>
      ) : (
        <div className="detail-history">
          {resource.data.items.map((activity) => {
            const effective = effectiveActivity(activity)

            return (
              <article
                key={activity.id}
                className="detail-history-item"
              >
                <div className="detail-record-heading">
                  <strong>{effective.activity_type}</strong>
                  <span>{formatDate(effective.activity_date)}</span>
                </div>

                <p className="detail-muted">
                  {activity.author_name}
                  {' · '}
                  {activity.is_imported
                    ? 'Imported activity'
                    : 'Analyst activity'}
                  {activity.corrections.length > 0
                    ? ' · Corrected'
                    : ''}
                </p>

                <p className="detail-activity-note">
                  {effective.note}
                </p>

                <small className="detail-muted">
                  Reported communication — not verified payment.
                </small>

                <div className="operation-actions">
                  <button
                    className="queue-button"
                    disabled={saving || showForm}
                    onClick={() => startCorrection(activity)}
                  >
                    Correct activity
                  </button>
                </div>

                {activity.corrections.length > 0 && (
                  <details className="detail-correction">
                    <summary>
                      Original record and correction history
                      ({activity.corrections.length})
                    </summary>

                    <h4>Original record</h4>
                    <p>
                      {activity.activity_type}
                      {' · '}
                      {formatDate(activity.activity_date)}
                    </p>
                    <p className="detail-activity-note">
                      {activity.note}
                    </p>

                    {activity.corrections.map((correction) => (
                      <div
                        key={correction.id}
                        className="operation-history-entry"
                      >
                        <strong>
                          {formatTimestamp(correction.corrected_at)}
                        </strong>
                        <p>Analyst #{correction.corrected_by}</p>
                        <p>Reason: {correction.reason}</p>
                        <p>Previous values</p>
                        <pre>{JSON.stringify(
                          correction.previous_values,
                          null,
                          2,
                        )}</pre>
                        <p>Corrected values</p>
                        <pre>{JSON.stringify(
                          correction.corrected_values,
                          null,
                          2,
                        )}</pre>
                      </div>
                    ))}
                  </details>
                )}
              </article>
            )
          })}
        </div>
      )}

      {resource.data && !resource.loading && !resource.error && (
        <div className="queue-pagination">
          <span>{resource.data.total} total activities</span>

          <button
            className="queue-button"
            disabled={offset === 0 || saving || showForm}
            onClick={() => {
              setOffset(Math.max(0, offset - PAGE_SIZE))
              resource.retry()
            }}
          >
            Previous
          </button>

          <button
            className="queue-button"
            disabled={
              offset + PAGE_SIZE >= resource.data.total
              || saving
              || showForm
            }
            onClick={() => {
              setOffset(offset + PAGE_SIZE)
              resource.retry()
            }}
          >
            Next
          </button>
        </div>
      )}
    </section>
  )
}
