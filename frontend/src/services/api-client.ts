import axios from 'axios'

import type { SessionResponse } from '../features/auth/auth-types'

const baseURL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export const apiClient = axios.create({
  baseURL,
  timeout: 15_000,
  withCredentials: true,
  headers: {
    Accept: 'application/json',
  },
})

let accessToken: string | null = null
let refreshRequest: Promise<SessionResponse> | null = null
let sessionListener: (session: SessionResponse | null) => void = () => undefined

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function getAccessToken() {
  return accessToken
}

export function setSessionListener(listener: (session: SessionResponse | null) => void) {
  sessionListener = listener
}

apiClient.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config
    const isAuthRequest = typeof request?.url === 'string' && request.url.startsWith('/auth/')
    if (error.response?.status !== 401 || request?._retried || isAuthRequest) {
      return Promise.reject(error)
    }

    request._retried = true
    refreshRequest ??= axios
      .post<SessionResponse>(`${baseURL}/auth/refresh`, undefined, { withCredentials: true })
      .then(({ data }) => {
        setAccessToken(data.access_token)
        sessionListener(data)
        return data
      })
      .catch((refreshError) => {
        setAccessToken(null)
        sessionListener(null)
        throw refreshError
      })
      .finally(() => {
        refreshRequest = null
      })

    const session = await refreshRequest
    request.headers.Authorization = `Bearer ${session.access_token}`
    return apiClient(request)
  },
)

