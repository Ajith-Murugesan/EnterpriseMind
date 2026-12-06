import type { PropsWithChildren } from 'react'
import { Navigate } from 'react-router-dom'

import { useAuthStore } from './auth-store'

interface PermissionRouteProps extends PropsWithChildren {
  permission: string
}

export function PermissionRoute({ children, permission }: PermissionRouteProps) {
  const allowed = useAuthStore((state) => state.hasPermission(permission))
  return allowed ? children : <Navigate to="/dashboard" replace />
}
