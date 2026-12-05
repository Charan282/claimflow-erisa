export interface Analyst {
  id: number
  email: string
  full_name: string
  is_active: boolean
}

export interface AuthenticationResponse {
  analyst: Analyst
  expires_at: string
}

export interface LoginCredentials {
  email: string
  password: string
}
