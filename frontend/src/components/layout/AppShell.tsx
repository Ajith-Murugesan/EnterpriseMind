import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { BrandMark } from '../common/BrandMark'
import { Icon, type IconName } from '../common/Icon'
import { useAuthStore } from '../../features/auth/auth-store'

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
      { label: 'Agent runs', path: '/agents', icon: 'agents' },
      { label: 'Approvals', path: '/approvals', icon: 'approvals', badge: '3' },
      { label: 'Reports', path: '/reports', icon: 'reports' },
      { label: 'Analytics', path: '/analytics', icon: 'analytics' },
    ],
  },
  {
    label: 'Administration',
    items: [
      { label: 'Users & roles', path: '/admin/users', icon: 'users' },
      { label: 'Models & prompts', path: '/admin/llm', icon: 'brain' },
      { label: 'System settings', path: '/admin/system', icon: 'settings' },
    ],
  },
]

export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const hasPermission = useAuthStore((state) => state.hasPermission)
  const currentLabel =
    navigation.flatMap((group) => group.items).find((item) => location.pathname.startsWith(item.path))
      ?.label ?? 'Workspace'

  return (
    <div className="app-shell">
      <aside className="sidebar">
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
                  >
                    <Icon name={item.icon} />
                    <span>{item.label}</span>
                    {item.badge ? <b>{item.badge}</b> : null}
                  </NavLink>
                ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-user">
          <NavLink to="/dashboard" className="user-identity">
            <span className="avatar">AM</span>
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
      <div className="main-shell">
        <header className="topbar">
          <div>
            <span>Workspace</span>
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

