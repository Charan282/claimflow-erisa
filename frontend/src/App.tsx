import LoginPage from './components/LoginPage'
import Workspace from './components/Workspace'
import { useAuth } from './hooks/useAuth'

import './App.css'

export default function App() {
  const { state, signIn, signOut, retry } = useAuth()

  if (state.status === 'loading') {
    return (
      <main className="centered-screen" role="status">
        <span className="brand-mark">CF</span>
        <h1>ClaimFlow</h1>
        <p className="muted">Checking your session…</p>
        <div className="spinner" aria-hidden="true" />
      </main>
    )
  }

  if (state.status === 'unavailable') {
    return (
      <main className="centered-screen">
        <span className="brand-mark">CF</span>
        <h1>Connection unavailable</h1>
        <p className="muted">
          Unable to connect to the ClaimFlow server.
        </p>
        <button className="secondary-button" onClick={retry}>
          Retry connection
        </button>
      </main>
    )
  }

  if (state.status === 'authenticated') {
    return (
      <Workspace
        session={state.session}
        onSignOut={signOut}
      />
    )
  }

  return <LoginPage onSignIn={signIn} />
}
