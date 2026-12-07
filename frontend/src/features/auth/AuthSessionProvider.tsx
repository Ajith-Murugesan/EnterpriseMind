import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, type PropsWithChildren } from 'react'

import { useAuthStore } from './auth-store'

export function AuthSessionProvider({ children }: PropsWithChildren) {
  const bootstrap = useAuthStore((state) => state.bootstrap)
  const userId = useAuthStore((state) => state.user?.id ?? null)
  const queryClient = useQueryClient()
  const previousUserId = useRef<string | null | undefined>(undefined)

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  useEffect(() => {
    if (previousUserId.current !== userId) {
      queryClient.clear()
      previousUserId.current = userId
    }
  }, [queryClient, userId])

  return children
}
