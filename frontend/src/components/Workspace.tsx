import { useState } from 'react'

import type {
  AuthenticationResponse,
} from '../types/authentication'

interface WorkspaceProps {
  session: AuthenticationResponse
  onSignOut: () => Promise<void>
}

export default function Workspace({
  session,
  onSignOut,
}: WorkspaceProps) {
  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState('')

  async function handleLogout() {
    if (signingOut) return

    setSigningOut(true)
    setError('')

    try {
      await onSignOut()
    } catch {
      setError(
        'Unable to sign out. Your session may still be active. Please retry.',
      )
    } finally {
      setSigningOut(false)
    }
  }

  return (
    <div className="workspace">
      <header className="workspace-header">
        <div className="brand">
          <span className="brand-mark">CF</span>
          <div>
            <strong>ClaimFlow</strong>
            <small>Analyst workspace</small>
          </div>
        </div>

        <div className="user-controls">
          <div className="user-identity">
            <strong>{session.analyst.full_name}</strong>
            <small>{session.analyst.email}</small>
          </div>

          <button
            className="secondary-button"
            onClick={handleLogout}
            disabled={signingOut}
          >
            {signingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>

      <main className="workspace-content">
        <p className="eyebrow">ANALYST WORKSPACE</p>

        <h1>Welcome, {session.analyst.full_name}</h1>

        <p className="muted">
          Manage denied and underpaid healthcare claims.
        </p>

        {error && (
          <div className="error-message" role="alert">
            {error}
          </div>
        )}

        <section className="session-card">
          <span className="status-label">
            Authenticated session
          </span>

          <h2>Your workspace is ready</h2>

          <p>
            Claims management and recovery analytics
            will be available here as development progresses.
          </p>

          <small>
            Session expires: {' '}
            {new Date(session.expires_at).toLocaleString()}
          </small>
        </section>
      </main>
    </div>
  )
}
