import type {
  AuthenticationResponse,
  LoginCredentials,
} from '../types/authentication'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  const response = await fetch(`/api/auth${path}`, {
    ...options,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
      ...options.headers,
    },
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Invalid email or password, or session expired.',
      403: 'This request is not permitted.',
      422: 'Please check the information you entered.',
      429: 'Too many login attempts. Please try again later.',
    }

    throw new ApiError(
      response.status,
      messages[response.status] ??
        'The server could not complete your request.',
    )
  }

  return response
}

function isAuthenticationResponse(
  value: unknown,
): value is AuthenticationResponse {
  if (typeof value !== 'object' || value === null) {
    return false
  }

  const data = value as Record<string, unknown>
  const analyst = data.analyst

  if (typeof analyst !== 'object' || analyst === null) {
    return false
  }

  const user = analyst as Record<string, unknown>

  return (
    typeof user.id === 'number' &&
    Number.isInteger(user.id) &&
    user.id > 0 &&
    typeof user.email === 'string' &&
    typeof user.full_name === 'string' &&
    user.is_active === true &&
    typeof data.expires_at === 'string' &&
    Number.isFinite(Date.parse(data.expires_at))
  )
}

async function parseAuthentication(
  response: Response,
): Promise<AuthenticationResponse> {
  const data: unknown = await response.json()

  if (!isAuthenticationResponse(data)) {
    throw new Error('Unexpected authentication response.')
  }

  return data
}

export async function login(
  credentials: LoginCredentials,
): Promise<AuthenticationResponse> {
  const response = await request('/login', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(credentials),
  })

  return parseAuthentication(response)
}

export async function getCurrentUser(
  signal?: AbortSignal,
): Promise<AuthenticationResponse> {
  const response = await request('/me', { signal })

  return parseAuthentication(response)
}

export async function logout(): Promise<void> {
  await request('/logout', {
    method: 'POST',
  })
}
