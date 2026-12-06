export type Role = 'ADMIN' | 'MANAGER' | 'EMPLOYEE' | 'SUPPORT_AGENT'

export interface AuthUser {
  id: string
  full_name: string
  email: string
  is_active: boolean
  role: Role
  permissions: string[]
  created_at: string
}

export interface SessionResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: AuthUser
}

export interface ApiProblem {
  code: string
  title: string
  detail: string
  request_id: string
}
