import {
  useEffect,
  useRef,
  useState,
} from 'react'

import type { FormEvent } from 'react'

import {
  uploadDataset,
  getImportHistory,
  getImportIssues,
} from '../services/imports'

import type {
  DatasetType,
  ImportRun,
  ImportIssue,
} from '../types/imports'

import './ImportsPage.css'

const DATASETS: {
  value: DatasetType
  label: string
  description: string
}[] = [
  {
    value: 'accounts',
    label: 'Hospital accounts',
    description: 'Hospital identities and locations',
  },
  {
    value: 'claims',
    label: 'Claims',
    description: 'Denied and underpaid insurance claims',
  },
  {
    value: 'payments',
    label: 'Payments',
    description: 'Actual payments received from payers',
  },
  {
    value: 'activities',
    label: 'Activities',
    description: 'Historical claim communications',
  },
]

const PAGE_SIZE = 25
const ISSUE_PAGE_SIZE = 50

function statusLabel(status: string): string {
  return status.replaceAll('_', ' ')
}

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'An unexpected error occurred.'
}

export default function ImportsPage() {
  const [dataset, setDataset] =
    useState<DatasetType>('accounts')

  const [file, setFile] =
    useState<File | null>(null)

  const [uploading, setUploading] =
    useState(false)

  const [result, setResult] =
    useState<ImportRun | null>(null)

  const [uploadError, setUploadError] =
    useState('')

  const [history, setHistory] =
    useState<ImportRun[]>([])

  const [historyLoading, setHistoryLoading] =
    useState(true)

  const [historyError, setHistoryError] =
    useState('')

  const [historyOffset, setHistoryOffset] =
    useState(0)

  const [refresh, setRefresh] =
    useState(0)

  const [selectedRun, setSelectedRun] =
    useState<ImportRun | null>(null)

  const [issues, setIssues] =
    useState<ImportIssue[]>([])

  const [issueOffset, setIssueOffset] =
    useState(0)

  const [issuesLoading, setIssuesLoading] =
    useState(false)

  const [issuesError, setIssuesError] =
    useState('')

  const fileInput = useRef<HTMLInputElement>(null)
  const issueRequest = useRef(0)

  useEffect(() => {
    const controller = new AbortController()

    getImportHistory(
      PAGE_SIZE,
      historyOffset,
      controller.signal,
    )
      .then((runs) => {
        if (controller.signal.aborted) return

        setHistory(runs)
        setHistoryError('')
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return

        setHistoryError(errorMessage(error))
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setHistoryLoading(false)
        }
      })

    return () => controller.abort()
  }, [historyOffset, refresh])

  function refreshHistory() {
    setHistoryLoading(true)
    setHistoryOffset(0)
    setRefresh((value) => value + 1)
  }

  function changeHistoryPage(offset: number) {
    setHistoryLoading(true)
    setHistoryOffset(offset)
  }

  async function handleUpload(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (!file || uploading) return

    setUploading(true)
    setUploadError('')
    setResult(null)

    try {
      const run = await uploadDataset(dataset, file)

      setResult(run)
      setFile(null)

      if (fileInput.current) {
        fileInput.current.value = ''
      }

      refreshHistory()
    } catch (error: unknown) {
      setUploadError(errorMessage(error))
    } finally {
      setUploading(false)
    }
  }

  async function viewIssues(
    run: ImportRun,
    offset = 0,
  ) {
    const requestId = ++issueRequest.current

    setSelectedRun(run)
    setIssueOffset(offset)
    setIssues([])
    setIssuesError('')
    setIssuesLoading(true)

    try {
      const records = await getImportIssues(
        run.id,
        ISSUE_PAGE_SIZE,
        offset,
      )

      if (requestId === issueRequest.current) {
        setIssues(records)
      }
    } catch (error: unknown) {
      if (requestId === issueRequest.current) {
        setIssuesError(errorMessage(error))
      }
    } finally {
      if (requestId === issueRequest.current) {
        setIssuesLoading(false)
      }
    }
  }

  function closeIssues() {
    issueRequest.current += 1
    setSelectedRun(null)
    setIssues([])
  }

  const selectedDataset = DATASETS.find(
    (item) => item.value === dataset,
  )

  return (
    <div className="imports-page">
      <div className="imports-heading">
        <span className="imports-eyebrow">
          DATA MANAGEMENT
        </span>

        <h1>Data imports</h1>

        <p>
          Import hospital files, review processing
          results and investigate data quality issues.
        </p>
      </div>

      <div className="import-guidance">
        <strong>Recommended import order</strong>

        <div className="import-order">
          <span>1. Accounts</span>
          <span>2. Claims</span>
          <span>3. Payments</span>
          <span>4. Activities</span>
        </div>

        <p>
          Accounts and claims must exist before
          their related payments and activities
          can be imported.
        </p>
      </div>

      <section className="import-panel">
        <h2>Upload dataset</h2>

        {import.meta.env.VITE_CLAIMFLOW_DEMO_MODE === 'true' && (
          <p className="import-alert import-warning">
            Only the original fictional CSV files supplied
            in the project repository are accepted.
            Do not upload real patient information.
          </p>
        )}

        <form onSubmit={handleUpload}>
          <div className="import-form-grid">
            <label className="import-field">
              <span>Dataset type</span>

              <select
                value={dataset}
                disabled={uploading}
                onChange={(event) =>
                  setDataset(
                    event.target.value as DatasetType,
                  )
                }
              >
                {DATASETS.map((item) => (
                  <option
                    key={item.value}
                    value={item.value}
                  >
                    {item.label}
                  </option>
                ))}
              </select>

              <small>
                {selectedDataset?.description}
              </small>
            </label>

            <label className="import-field">
              <span>CSV file</span>

              <input
                ref={fileInput}
                type="file"
                accept=".csv,text/csv"
                disabled={uploading}
                required
                onChange={(event) =>
                  setFile(
                    event.target.files?.[0] ?? null,
                  )
                }
              />

              <small>Maximum file size: 5 MiB</small>
            </label>
          </div>

          {uploadError && (
            <div
              className="import-alert import-error"
              role="alert"
            >
              {uploadError}
            </div>
          )}

          <button
            type="submit"
            className="primary-button"
            disabled={!file || uploading}
          >
            {uploading
              ? 'Processing import…'
              : 'Import dataset'}
          </button>
        </form>
      </section>

      {result && (
        <section
          className="import-panel"
          aria-live="polite"
        >
          <div className="import-panel-heading">
            <h2>Import result</h2>

            <span
              className={`import-status ${result.status}`}
            >
              {statusLabel(result.status)}
            </span>
          </div>

          <p className="import-filename">
            {result.filename} · Run #{result.id}
          </p>

          <div className="import-metrics">
            {[
              ['Total rows', result.total_rows],
              ['Inserted', result.inserted_rows],
              ['Updated', result.updated_rows],
              ['Skipped', result.skipped_rows],
              ['Rejected', result.rejected_rows],
            ].map(([label, value]) => (
              <div
                className="import-metric"
                key={label}
              >
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>

          {result.status === 'failed' && (
            <p className="import-alert import-error">
              Import processing failed. Review the
              issues before retrying.
            </p>
          )}

          {result.status === 'completed_with_issues' && (
            <p className="import-alert import-warning">
              Import completed with data quality
              issues. Review the issue details.
            </p>
          )}

          {result.status === 'completed' && (
            <p className="import-alert import-success">
              Import completed successfully.
            </p>
          )}

          <button
            type="button"
            className="import-secondary-button"
            onClick={() => void viewIssues(result)}
          >
            View import issues
          </button>
        </section>
      )}

      <section className="import-panel">
        <div className="import-panel-heading">
          <h2>Import history</h2>

          <button
            type="button"
            className="import-secondary-button"
            onClick={refreshHistory}
            disabled={historyLoading}
          >
            Refresh
          </button>
        </div>

        {historyLoading ? (
          <p role="status">Loading import history…</p>
        ) : historyError ? (
          <p className="import-error" role="alert">
            {historyError}
          </p>
        ) : history.length === 0 ? (
          <p>No imports found on this page.</p>
        ) : (
          <div className="import-table-wrapper">
            <table className="import-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Dataset / file</th>
                  <th>Status</th>
                  <th>Total</th>
                  <th>Inserted</th>
                  <th>Updated</th>
                  <th>Skipped</th>
                  <th>Rejected</th>
                  <th>Started</th>
                  <th>Details</th>
                </tr>
              </thead>

              <tbody>
                {history.map((run) => (
                  <tr key={run.id}>
                    <td>#{run.id}</td>

                    <td>
                      <strong>{run.dataset_type}</strong>
                      <small>{run.filename}</small>
                    </td>

                    <td>
                      <span
                        className={`import-status ${run.status}`}
                      >
                        {statusLabel(run.status)}
                      </span>
                    </td>

                    <td>{run.total_rows}</td>
                    <td>{run.inserted_rows}</td>
                    <td>{run.updated_rows}</td>
                    <td>{run.skipped_rows}</td>
                    <td>{run.rejected_rows}</td>

                    <td>
                      {new Date(
                        run.started_at,
                      ).toLocaleString()}
                    </td>

                    <td>
                      <button
                        type="button"
                        className="import-link-button"
                        onClick={() =>
                          void viewIssues(run)
                        }
                      >
                        View issues
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="import-pagination">
          <button
            className="import-secondary-button"
            disabled={
              historyOffset === 0 || historyLoading
            }
            onClick={() =>
              changeHistoryPage(
                historyOffset - PAGE_SIZE,
              )
            }
          >
            Previous
          </button>

          <span>
            Page {historyOffset / PAGE_SIZE + 1}
          </span>

          <button
            className="import-secondary-button"
            disabled={
              history.length < PAGE_SIZE
              || historyLoading
              || Boolean(historyError)
            }
            onClick={() =>
              changeHistoryPage(
                historyOffset + PAGE_SIZE,
              )
            }
          >
            Next
          </button>
        </div>
      </section>

      {selectedRun && (
        <section className="import-panel">
          <div className="import-panel-heading">
            <h2>
              Issues — Run #{selectedRun.id}
            </h2>

            <button
              className="import-secondary-button"
              onClick={closeIssues}
            >
              Close
            </button>
          </div>

          {issuesLoading ? (
            <p role="status">Loading issues…</p>
          ) : issuesError ? (
            <p className="import-error" role="alert">
              {issuesError}
            </p>
          ) : issues.length === 0 ? (
            <p>No issues found on this page.</p>
          ) : (
            <div className="import-table-wrapper">
              <table className="import-table">
                <thead>
                  <tr>
                    <th>Row</th>
                    <th>Severity</th>
                    <th>Issue</th>
                    <th>Description</th>
                    <th>Resolution</th>
                  </tr>
                </thead>

                <tbody>
                  {issues.map((issue) => (
                    <tr key={issue.id}>
                      <td>
                        {issue.row_number ?? 'File'}
                      </td>

                      <td>
                        <span
                          className={
                            `issue-severity ${issue.severity}`
                          }
                        >
                          {issue.severity}
                        </span>
                      </td>

                      <td>{issue.error_code}</td>
                      <td>{issue.message}</td>
                      <td>{issue.resolution_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="import-pagination">
            <button
              className="import-secondary-button"
              disabled={
                issueOffset === 0 || issuesLoading
              }
              onClick={() =>
                void viewIssues(
                  selectedRun,
                  issueOffset - ISSUE_PAGE_SIZE,
                )
              }
            >
              Previous
            </button>

            <span>
              Page {issueOffset / ISSUE_PAGE_SIZE + 1}
            </span>

            <button
              className="import-secondary-button"
              disabled={
                issues.length < ISSUE_PAGE_SIZE
                || issuesLoading
                || Boolean(issuesError)
              }
              onClick={() =>
                void viewIssues(
                  selectedRun,
                  issueOffset + ISSUE_PAGE_SIZE,
                )
              }
            >
              Next
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
