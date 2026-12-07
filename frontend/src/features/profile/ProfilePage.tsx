import { Icon } from '../../components/common/Icon'
import { useAuthStore } from '../auth/auth-store'

function displayPermission(permission: string) {
  return permission
    .split(':')
    .map((part) => part.replaceAll('_', ' '))
    .join(' · ')
}

export function ProfilePage() {
  const user = useAuthStore((state) => state.user)
  const initials =
    user?.full_name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || 'EM'

  if (!user) {
    return null
  }

  return (
    <div className="page profile-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Account</div>
          <h1>Profile &amp; security</h1>
          <p>Review your identity, account status, role, and effective permissions.</p>
        </div>
      </header>

      <section className="profile-hero">
        <div className="profile-cover" />
        <div className="profile-summary">
          <div className="profile-avatar">{initials}</div>
          <div>
            <h2>{user.full_name}</h2>
            <p>{user.email} · {user.role.replaceAll('_', ' ').toLowerCase()}</p>
          </div>
          <span className={`profile-account-status ${user.is_active ? 'active' : 'inactive'}`}>
            {user.is_active ? 'Active account' : 'Inactive account'}
          </span>
        </div>
      </section>

      <div className="profile-grid">
        <section className="profile-card">
          <header><h2>Personal information</h2></header>
          <dl className="profile-details">
            <div><dt>Full name</dt><dd>{user.full_name}</dd></div>
            <div><dt>Work email</dt><dd>{user.email}</dd></div>
            <div><dt>Role</dt><dd>{user.role.replaceAll('_', ' ')}</dd></div>
            <div><dt>Member since</dt><dd>{new Date(user.created_at).toLocaleDateString()}</dd></div>
          </dl>
        </section>

        <div className="profile-side">
          <section className="profile-card">
            <header><h2>Security</h2></header>
            <div className="profile-security-row">
              <Icon name="shield" />
              <div><strong>Protected account</strong><p>Your access is controlled by enterprise role permissions.</p></div>
            </div>
            <div className="profile-security-row">
              <Icon name="check" />
              <div><strong>Account status</strong><p>{user.is_active ? 'Enabled and available for sign-in.' : 'Access has been disabled.'}</p></div>
            </div>
          </section>

          <section className="profile-card">
            <header><h2>Effective permissions</h2></header>
            <div className="profile-permissions">
              {user.permissions.map((permission) => (
                <span key={permission}>{displayPermission(permission)}</span>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
