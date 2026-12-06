import { apiClient } from '../../services/api-client'
import type { AuthUser, SessionResponse } from './auth-types'

export interface LoginCredentials {
  email: string
  password: string
}

export interface RegistrationDetails extends LoginCredentials {
  full_name: string
}

export async function login(credentials: LoginCredentials): Promise<SessionResponse> {
  const { data } = await apiClient.post<SessionResponse>('/auth/login', credentials)
  return data
}

export async function register(details: RegistrationDetails): Promise<AuthUser> {
  const { data } = await apiClient.post<AuthUser>('/auth/register', details)
  return data
}

export async function refreshSession(): Promise<SessionResponse> {
  const { data } = await apiClient.post<SessionResponse>('/auth/refresh')
  return data
}

export async function logout(): Promise<void> {
  await apiClient.post('/auth/logout')
}
