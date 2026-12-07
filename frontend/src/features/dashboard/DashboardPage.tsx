import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { Icon, type IconName } from '../../components/common/Icon'
import { getLiveness } from '../../services/health-service'
import { getOverview } from '../analytics/analytics-service'
import { useAuthStore } from '../auth/auth-store'

const today = new Intl.DateTimeFormat(undefined, {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
}).format(new Date())

export function DashboardPage() {
  const user = useAuthStore((state) => state.user)
  const health = useQuery({
    queryKey: ['health', 'live'],
    queryFn: getLiveness,
    refetchInterval: 30_000,
  })
  const overview = useQuery({
    queryKey: ['analytics', 'overview'],
    queryFn: getOverview,
  })
  const metrics: Array<{ label: string; value: number; icon: IconName; tone: string }> = [
    { label: 'Questions answered', value: overview.data?.counts.questions ?? 0, icon: 'chat', tone: 'cyan' },
    { label: 'Knowledge documents', value: overview.data?.counts.documents ?? 0, icon: 'documents', tone: 'violet' },
    { label: 'Agent executions', value: overview.data?.counts.agent_executions ?? 0, icon: 'agents', tone: 'lime' },
    { label: 'Awaiting approval', value: overview.data?.counts.pending_approvals ?? 0, icon: 'approvals', tone: 'orange' },
  ]
  const firstName = user?.full_name.split(' ')[0] ?? 'there'

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <div className="page-kicker">{today}</div>
          <h1>Good morning, {firstName}</h1>
          <p>Here is what your enterprise intelligence workspace is working on.</p>
        </div>
        <div className="page-actions">
          <Link className="secondary-button" to="/documents/upload">
            <Icon name="upload" /> Add knowledge
          </Link>
          <Link className="primary-button" to="/chat">
            <Icon name="plus" /> Ask EnterpriseMind
          </Link>
        </div>
      </header>

      <section className="hero-card">
        <div>
          <span>Enterprise pulse</span>
          <h2>Knowledge that moves at the speed of your decisions.</h2>
          <p>
            {overview.data?.inclusion ?? 'Your authorized workspace activity is summarized here.'}
          </p>
          <div className="hero-actions">
            <Link className="accent-button" to="/approvals">
              Review approvals <Icon name="arrow" />
            </Link>
            <Link className="hero-link" to="/agents">View live activity</Link>
          </div>
        </div>
        <div className="mind-map">
          <span className="mind-core"><Icon name="brain" /></span>
          <span><Icon name="documents" /></span>
          <span><Icon name="agents" /></span>
          <span><Icon name="reports" /></span>
          <span><Icon name="approvals" /></span>
        </div>
      </section>

      <div className="section-heading">
        <h2>Today at a glance</h2>
        <span
          className={`service-status ${
            health.isSuccess ? 'service-status--online' : 'service-status--connecting'
          }`}
        >
          API {health.isSuccess ? 'online' : 'connecting'}
        </span>
      </div>
      <section className="metric-grid">
        {metrics.map((metric) => (
          <article className={`metric-card metric-card--${metric.tone}`} key={metric.label}>
            <Icon name={metric.icon} />
            <strong>{metric.value.toLocaleString()}</strong>
            <span>{metric.label}</span>
          </article>
        ))}
      </section>

      <div className="section-heading">
        <h2>Start something useful</h2>
      </div>
      <section className="quick-action-grid">
        {[
          ['chat', 'Ask a question', 'Get a cited answer from enterprise knowledge.', '/chat'],
          ['upload', 'Add documents', 'Expand the shared source of truth.', '/documents/upload'],
          ['agents', 'Run a workflow', 'Coordinate specialist agents on complex work.', '/agents'],
          ['reports', 'Create a report', 'Turn investigation results into action.', '/reports'],
        ].map(([icon, title, detail, path]) => (
          <Link className="quick-action" to={path} key={title}>
            <span><Icon name={icon as IconName} /></span>
            <div><h3>{title}</h3><p>{detail}</p></div>
          </Link>
        ))}
      </section>

      <section className="content-grid">
        <article className="content-card">
          <header>
            <h2>Recent activity</h2>
            <Link to="/agents">View all</Link>
          </header>
          {overview.data?.recent_activity.map((activity) => (
            <Link className="activity-row" to={activity.href} key={`${activity.kind}-${activity.id}`}>
              <span className="activity-icon">
                <Icon name={activity.kind === 'report' ? 'reports' : 'agents'} />
              </span>
              <span>
                <strong>{activity.title}</strong>
                <small>{activity.detail} · {new Date(activity.occurred_at).toLocaleString()}</small>
              </span>
            </Link>
          ))}
          {!overview.data?.recent_activity.length ? <p className="empty-copy">Your recent activity will appear here.</p> : null}
        </article>
        <article className="content-card">
          <header>
            <h2>System confidence</h2>
            <span className="status-pill">Measured</span>
          </header>
          <div className="confidence">
            <strong>Live</strong>
            <span>Authorized metrics only</span>
            <div>
              <i style={{ width: '100%' }} />
            </div>
          </div>
          <div className="confidence">
            <strong>{overview.data?.counts.reports ?? 0}</strong>
            <span>Reports generated in this range</span>
            <div>
              <i style={{ width: overview.data?.counts.reports ? '100%' : '0%' }} />
            </div>
          </div>
          <Link className="secondary-button analytics-link" to="/analytics">
            Open analytics
          </Link>
        </article>
      </section>
    </div>
  )
}

