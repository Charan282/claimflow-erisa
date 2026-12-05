import { useEffect, useState } from 'react'

import {
  ApiError,
  getCurrentUser,
  login,
  logout,
} from '../services/authentication'

import type {
  AuthenticationResponse,
  LoginCredentials,
} from '../types/authentication'

type AuthState =
  | { status: 'loading' }
  | { status: 'anonymous' }
  | { status: 'authenticated'; session: AuthenticationResponse }
  | { status: 'unavailable' }

export function useAuth() {
  const [state, setState] = useState<AuthState>({
    status: 'loading',
  })

  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    getCurrentUser(controller.signal)
      .then((session) => {
        if (!controller.signal.aborted) {
          setState({
            status: 'authenticated',
            session,
          })
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return
        }

        if (error instanceof ApiError && error.status === 401) {
          setState({ status: 'anonymous' })
        } else {
          setState({ status: 'unavailable' })
        }
      })

    return () => controller.abort()
  }, [attempt])

  useEffect(() => {
    if (state.status !== 'authenticated') {
      return
    }

    const remaining =
      Date.parse(state.session.expires_at) - Date.now()

    const timer = window.setTimeout(() => {
      setState({ status: 'loading' })
      setAttempt((previous) => previous + 1)
    }, Math.max(1000, remaining + 1000))

    return () => window.clearTimeout(timer)
  }, [state])

  async function signIn(credentials: LoginCredentials) {
    const session = await login(credentials)

    setState({
      status: 'authenticated',
      session,
    })
  }

  async function signOut() {
    await logout()

    setState({
      status: 'anonymous',
    })
  }

  function retry() {
    setState({ status: 'loading' })
    setAttempt((previous) => previous + 1)
  }

  return {
    state,
    signIn,
    signOut,
    retry,
  }
}
