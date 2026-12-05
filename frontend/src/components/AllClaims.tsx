import {
  useCallback,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import { searchClaims } from '../services/claimDetail'
import { useClaimResource } from '../hooks/useClaimResource'
import { money } from '../utils/claimFormatting'

import './ClaimDetail.css'

const PAGE_SIZE = 25

interface AllClaimsProps {
  onOpenClaim: (claimId: number) => void
}

export default function AllClaims({
  onOpenClaim,
}: AllClaimsProps) {
  const [input, setInput] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)

  const loader = useCallback(
    (signal: AbortSignal) => searchClaims(
      search,
      status,
      offset,
      PAGE_SIZE,
      signal,
    ),
    [search, status, offset],
  )

  const {
    data,
    loading,
    error,
    retry,
  } = useClaimResource(loader)

  function submit(event: FormEvent) {
    event.preventDefault()
    setSearch(input.trim())
    setOffset(0)
    retry()
  }

  return (
    <div className="claims-queue">
      <div className="queue-heading">
        <div>
          <span className="queue-eyebrow">
            CLAIMS OPERATIONS
          </span>

          <h1>All claims</h1>

          <p>
            Search the complete claim inventory,
            including closed and recovered claims.
          </p>
        </div>

        <button
          className="queue-button"
          onClick={retry}
          disabled={loading}
        >
          Refresh
        </button>
      </div>

      <section className="queue-panel">
        <form
          className="queue-filters"
          onSubmit={submit}
        >
          <label className="queue-field queue-search">
            <span>Search claims</span>

            <input
              value={input}
              maxLength={200}
              placeholder="Claim, hospital, account or payer..."
              onChange={(event) =>
                setInput(event.target.value)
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
                retry()
              }}
            >
              <option value="">All statuses</option>
              <option value="New">New</option>
              <option value="In Review">In Review</option>
              <option value="Appealed">Appealed</option>
              <option value="Paid">Paid</option>
              <option value="Denied - Final">
                Denied - Final
              </option>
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
            onClick={() => {
              setInput('')
              setSearch('')
              setStatus('')
              setOffset(0)
              retry()
            }}
          >
            Clear
          </button>
        </form>

        {loading ? (
          <p role="status" className="queue-message">
            Loading claims…
          </p>
        ) : error ? (
          <div className="queue-error" role="alert">
            <p>{error}</p>

            <button
              className="queue-button"
              onClick={retry}
            >
              Retry
            </button>
          </div>
        ) : !data?.items.length ? (
          <p className="queue-message">
            No claims match your search.
          </p>
        ) : (
          <>
            <div className="queue-table-heading">
              <h2>Claim inventory</h2>
              <span>{data.total} matching claims</span>
            </div>

            <div className="queue-table-wrapper">
              <table className="queue-table">
                <thead>
                  <tr>
                    <th>Claim / Hospital</th>
                    <th>Payer</th>
                    <th>Status</th>
                    <th>Expected</th>
                    <th>Recovered</th>
                    <th>Outstanding</th>
                  </tr>
                </thead>

                <tbody>
                  {data.items.map((claim) => (
                    <tr key={claim.claim_id}>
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
                      </td>

                      <td>{claim.payer_name ?? 'Unknown'}</td>

                      <td>
                        <span className="queue-status">
                          {claim.status}
                        </span>
                      </td>

                      <td className="queue-numeric">
                        {money(claim.expected_amount_cents)}
                      </td>

                      <td className="queue-numeric queue-recovered">
                        {money(claim.recovered_amount_cents)}
                      </td>

                      <td className="queue-numeric">
                        {money(claim.outstanding_amount_cents)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {data && !loading && !error && (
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
    </div>
  )
}
