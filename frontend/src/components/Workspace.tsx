import { useState } from 'react'

import type {
  AuthenticationResponse,
} from '../types/authentication'

import ClaimsQueue from './ClaimsQueue'
import ImportsPage from './ImportsPage'

import './Workspace.css'

interface WorkspaceProps {
  session: AuthenticationResponse
  onSignOut: () => Promise<void>
}

type WorkspacePage = 'queue' | 'imports'

export default function Workspace({
  session,
  onSignOut,
}: WorkspaceProps) {
  const [page, setPage] =
    useState<WorkspacePage>('queue')

  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState('')

  async function handleSignOut() {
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
    <div className="cf-workspace">
      <header className="cf-header">
        <div className="cf-header-inner">
          <div className="cf-brand">
            <div className="cf-logo">CF</div>

            <div>
              <strong>ClaimFlow</strong>
              <small>Healthcare Claims Recovery</small>
            </div>
          </div>

          <div className="cf-user">
            <div className="cf-user-details">
              <strong>{session.analyst.full_name}</strong>
              <small>{session.analyst.email}</small>
            </div>

            <button
              className="cf-signout"
              disabled={signingOut}
              onClick={() => void handleSignOut()}
            >
              {signingOut ? 'Signing out…' : 'Sign out'}
            </button>
          </div>
        </div>
      </header>

      <nav
        className="cf-navigation"
        aria-label="Workspace navigation"
      >
        <div className="cf-navigation-inner">
          <button
            className={page === 'queue' ? 'active' : ''}
            aria-current={
              page === 'queue' ? 'page' : undefined
            }
            onClick={() => setPage('queue')}
          >
            Work queue
          </button>

          <button
            className={page === 'imports' ? 'active' : ''}
            aria-current={
              page === 'imports' ? 'page' : undefined
            }
            onClick={() => setPage('imports')}
          >
            Data imports
          </button>
        </div>
      </nav>

      <main className="cf-content">
        {error && (
          <div className="cf-error" role="alert">
            {error}
          </div>
        )}

        {page === 'queue'
          ? <ClaimsQueue />
          : <ImportsPage />}
      </main>

      <footer className="cf-footer">
        ClaimFlow · Authorized analyst workspace
      </footer>
    </div>
  )
}
