
import { useEffect, useState } from 'react'
import { checkHealth } from './services/api'
import './App.css'

type ConnectionStatus =
  | 'loading'
  | 'connected'
  | 'disconnected'

function App() {
  const [status, setStatus] =
    useState<ConnectionStatus>('loading')

  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    checkHealth(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) {
          setStatus('connected')
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setStatus('disconnected')
        }
      })

    return () => controller.abort()
  }, [attempt])

  function retryConnection() {
    setStatus('loading')
    setAttempt((previous) => previous + 1)
  }

  const statusLabel = {
    loading: 'Checking connection...',
    connected: 'Connected',
    disconnected: 'Disconnected',
  }[status]

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <div className="brand-logo">CF</div>
          <div>
            <h1>ClaimFlow</h1>
            <p>Healthcare Claims Recovery</p>
          </div>
        </div>

        <span className="environment-label">
          Development
        </span>
      </header>

      <main className="main-content">
        <section className="welcome-section">
          <p className="eyebrow">CLAIMS MANAGEMENT PLATFORM</p>
          <h2>Welcome to ClaimFlow</h2>
          <p>
            Manage insurance claims, track appeals,
            and monitor financial recovery.
          </p>
        </section>

        <section className="status-card">
          <h3>System Status</h3>
          <p className="card-description">
            Application connectivity and infrastructure.
          </p>

          <div className="status-row">
            <span>Frontend</span>
            <span className="status connected">
              Operational
            </span>
          </div>

          <div className="status-row">
            <span>Backend API</span>
            <span
              className={`status ${status}`}
              role="status"
            >
              {statusLabel}
            </span>
          </div>

          <div className="status-row">
            <span>Database</span>
            <span className="status pending">
              Pending setup
            </span>
          </div>

          <button
            className="retry-button"
            onClick={retryConnection}
            disabled={status === 'loading'}
          >
            {status === 'loading'
              ? 'Checking...'
              : 'Check Connection'}
          </button>
        </section>
      </main>

      <footer className="app-footer">
        ClaimFlow · Claims Recovery Management · v0.1.0
      </footer>
    </div>
  )
}

export default App
