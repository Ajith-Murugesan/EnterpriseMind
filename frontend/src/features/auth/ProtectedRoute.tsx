import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuthStore } from './auth-store'

export function ProtectedRoute() {
  const location = useLocation()
  const status = useAuthStore((state) => state.status)

  if (status === 'loading') {
    return <main className="session-loading">Restoring your secure session…</main>
  }
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}
