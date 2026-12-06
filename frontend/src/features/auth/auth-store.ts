import { create } from 'zustand'

import { setAccessToken, setSessionListener } from '../../services/api-client'
import * as authService from './auth-service'
import type { AuthUser, SessionResponse } from './auth-types'

type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

interface AuthState {
  status: AuthStatus
  user: AuthUser | null
  bootstrap: () => Promise<void>
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  hasPermission: (permission: string) => boolean
}

function applySession(
  set: (state: Partial<AuthState>) => void,
  session: SessionResponse | null,
) {
  setAccessToken(session?.access_token ?? null)
  set({
    status: session ? 'authenticated' : 'anonymous',
    user: session?.user ?? null,
  })
}

export const useAuthStore = create<AuthState>((set, get) => ({
  status: 'loading',
  user: null,
  bootstrap: async () => {
    try {
      applySession(set, await authService.refreshSession())
    } catch {
      applySession(set, null)
    }
  },
  login: async (email, password) => {
    applySession(set, await authService.login({ email, password }))
  },
  logout: async () => {
    try {
      await authService.logout()
    } finally {
      applySession(set, null)
    }
  },
  hasPermission: (permission) => get().user?.permissions.includes(permission) ?? false,
}))

setSessionListener((session) => applySession(useAuthStore.setState, session))
