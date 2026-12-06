import { useEffect, type PropsWithChildren } from 'react'

import { useAuthStore } from './auth-store'

export function AuthSessionProvider({ children }: PropsWithChildren) {
  const bootstrap = useAuthStore((state) => state.bootstrap)

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  return children
}
