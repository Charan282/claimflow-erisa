import DemoNotice from './DemoNotice'
import { useState } from 'react'
import type { FormEvent } from 'react'

import { ApiError } from '../services/authentication'
import type { LoginCredentials } from '../types/authentication'

interface LoginPageProps {
  onSignIn: (credentials: LoginCredentials) => Promise<void>
}

export default function LoginPage({
  onSignIn,
}: LoginPageProps) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (submitting) return

    setError('')
    setSubmitting(true)

    try {
      await onSignIn({
        email: email.trim(),
        password,
      })
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        setError(
          error.status === 401
            ? 'Invalid email or password.'
            : error.message,
        )
      } else {
        setError(
          'Unable to connect to ClaimFlow. Please try again.',
        )
      }
    } finally {
      setPassword('')
      setSubmitting(false)
    }
  }

  return (
    <main className="login-layout">
      <section className="brand-panel">
        <div className="brand">
          <span className="brand-mark">CF</span>
          <div>
            <strong>ClaimFlow</strong>
            <small>Healthcare Claims Recovery</small>
          </div>
        </div>

        <div className="brand-content">
          <h1>Recover more.<br />Work smarter.</h1>

          <p>
            A focused workspace for healthcare claims
            recovery professionals.
          </p>

          <ul className="feature-list">
            <li>Prioritize time-sensitive claims</li>
            <li>Track payments and recovery</li>
            <li>Maintain complete claim histories</li>
          </ul>
        </div>

        <footer>ClaimFlow · Secure analyst workspace</footer>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <DemoNotice />
          <h2>Welcome back</h2>

          <p className="muted">
            Sign in to your analyst workspace.
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-field">
              <label htmlFor="email">Email address</label>

              <input
                id="email"
                name="email"
                type="email"
                autoComplete="username"
                placeholder="Enter your email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                maxLength={254}
                disabled={submitting}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="password">Password</label>

              <div className="password-field">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  maxLength={128}
                  disabled={submitting}
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  aria-label={
                    showPassword ? 'Hide password' : 'Show password'
                  }
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword(!showPassword)}
                  disabled={submitting}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </div>

            {error && (
              <div className="error-message" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="primary-button"
              disabled={submitting}
            >
              {submitting ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <p className="login-notice">
            Authorized analysts only
          </p>
        </div>

        <footer className="login-footer">
          Protected access · ClaimFlow v0.1.0
        </footer>
      </section>
    </main>
  )
}
