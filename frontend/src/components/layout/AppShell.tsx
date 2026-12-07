import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { BrandMark } from '../common/BrandMark'
import { Icon, type IconName } from '../common/Icon'
import { useAuthStore } from '../../features/auth/auth-store'
import { listApprovals } from '../../features/approvals/approval-service'

interface NavigationItem {
  label: string
  path: string
  icon: IconName
  badge?: string
}

const navigation: Array<{ label: string; items: NavigationItem[] }> = [
  {
    label: 'Workspace',
    items: [
      { label: 'Overview', path: '/dashboard', icon: 'home' },
      { label: 'AI Assistant', path: '/chat', icon: 'chat' },
      { label: 'Knowledge', path: '/knowledge', icon: 'knowledge' },
      { label: 'Documents', path: '/documents', icon: 'documents' },
    ],
  },
  {
    label: 'Operations',
    items: [
      { label: 'Business tools', path: '/tools', icon: 'tools' },
      { label: 'Agent runs', path: '/agents', icon: 'agents' },
      { label: 'Approvals', path: '/approvals', icon: 'approvals' },
      { label: 'Reports', path: '/reports', icon: 'reports' },
      { label: 'Analytics', path: '/analytics', icon: 'analytics' },
    ],
  },
  {
    label: 'Administration',
    items: [
      { label: 'Users & roles', path: '/admin/users', icon: 'users' },
      { label: 'AI configuration', path: '/admin/llm', icon: 'brain' },
      { label: 'Tools & safety', path: '/admin/guardrails', icon: 'shield' },
      { label: 'System', path: '/admin/observability', icon: 'activity' },
    ],
  },
]

export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const hasPermission = useAuthStore((state) => state.hasPermission)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const canReviewApprovals = hasPermission('approval:review')
  const initials = user?.full_name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('') || 'EM'
  const pendingApprovals = useQuery({
    queryKey: ['approvals', 'pending'],
    queryFn: () => listApprovals('pending'),
    enabled: canReviewApprovals,
    refetchInterval: canReviewApprovals ? 10000 : false,
  })
  const currentLabel =
    location.pathname.startsWith('/profile')
      ? 'Profile & security'
      : navigation.flatMap((group) => group.items).find((item) => location.pathname.startsWith(item.path))
        ?.label ?? 'Workspace'
  const currentSection = location.pathname.startsWith('/profile')
    ? 'Account'
    : location.pathname.startsWith('/documents') ||
    location.pathname.startsWith('/knowledge')
    ? 'Knowledge'
    : location.pathname.startsWith('/admin')
      ? 'Administration'
      : ['/tools', '/agents', '/approvals', '/reports', '/analytics'].some((path) =>
          location.pathname.startsWith(path),
        )
        ? 'Operations'
        : 'Workspace'

  return (
    <div className={`app-shell${mobileMenuOpen ? ' menu-open' : ''}`}>
      <aside className={`sidebar${mobileMenuOpen ? ' open' : ''}`}>
        <NavLink className="sidebar-brand" to="/dashboard">
          <BrandMark />
          <span>
            <strong>EnterpriseMind</strong>
            <small>Intelligence OS</small>
          </span>
        </NavLink>
        <nav className="sidebar-nav" aria-label="Primary navigation">
          {navigation.map((group) => (
            <div className="nav-group" key={group.label}>
              <p>{group.label}</p>
              {group.items
                .filter(() => group.label !== 'Administration' || hasPermission('admin:manage'))
                .map((item) => (
                  <NavLink
                    className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
                    key={item.path}
                    to={item.path}
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    <Icon name={item.icon} />
                    <span>{item.label}</span>
                    {item.path === '/approvals' && pendingApprovals.data?.total ? (
                      <b>{pendingApprovals.data.total}</b>
                    ) : item.badge ? <b>{item.badge}</b> : null}
                  </NavLink>
                ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-user">
          <NavLink to="/profile" className="user-identity">
            <span className="avatar">{initials}</span>
            <span>
              <strong>{user?.full_name}</strong>
              <small>{user?.role.replace('_', ' ').toLowerCase()} workspace</small>
            </span>
          </NavLink>
          <button
            type="button"
            aria-label="Log out"
            onClick={() => {
              void logout().then(() => navigate('/login', { replace: true }))
            }}
          >
            <Icon name="logout" />
          </button>
        </div>
      </aside>
      <button
        className="mobile-overlay"
        type="button"
        aria-label="Close navigation"
        onClick={() => setMobileMenuOpen(false)}
      />
      <div className="main-shell">
        <header className="topbar">
          <button
            type="button"
            className="icon-button mobile-menu"
            aria-label="Open navigation"
            onClick={() => setMobileMenuOpen(true)}
          >
            <Icon name="menu" />
          </button>
          <div className="breadcrumbs">
            <span>{currentSection}</span>
            <strong>{currentLabel}</strong>
          </div>
          <div className="topbar-actions">
            <button type="button" className="search-trigger">
              <Icon name="search" />
              <span>Search or jump to...</span>
              <kbd>⌘ K</kbd>
            </button>
            <button type="button" className="icon-button" aria-label="Notifications">
              <Icon name="bell" />
            </button>
          </div>
        </header>
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  )
}

