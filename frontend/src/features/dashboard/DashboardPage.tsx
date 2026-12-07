import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { Icon, type IconName } from '../../components/common/Icon'
import { getLiveness } from '../../services/health-service'

const metrics: Array<{
  label: string
  value: string
  icon: IconName
  tone: string
}> = [
  { label: 'Questions answered', value: '148', icon: 'chat', tone: 'cyan' },
  { label: 'Knowledge documents', value: '2,486', icon: 'documents', tone: 'violet' },
  { label: 'Agent executions', value: '36', icon: 'agents', tone: 'lime' },
  { label: 'Awaiting approval', value: '3', icon: 'approvals', tone: 'orange' },
]

export function DashboardPage() {
  const health = useQuery({
    queryKey: ['health', 'live'],
    queryFn: getLiveness,
    refetchInterval: 30_000,
  })

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Monday, 7 December</div>
          <h1>Good morning, Ajith</h1>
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
            Three agent workflows are active, with one customer resolution waiting for approval.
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
            <strong>{metric.value}</strong>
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
          {[
            ['Customer complaint resolution completed', 'Report RPT-218 • 12 minutes ago'],
            ['Refund & Returns Policy reprocessed', 'Knowledge Base • 38 minutes ago'],
            ['Order investigation is running', 'Execution RUN-2841 • 2 of 4 agents finished'],
            ['Customer email draft needs review', 'Requested by Support Agent • 1 hour ago'],
          ].map(([title, detail]) => (
            <div className="activity-row" key={title}>
              <span className="activity-icon">
                <Icon name="reports" />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{detail}</small>
              </span>
            </div>
          ))}
        </article>
        <article className="content-card">
          <header>
            <h2>System confidence</h2>
            <span className="status-pill">Healthy</span>
          </header>
          <div className="confidence">
            <strong>94.8%</strong>
            <span>Answer groundedness</span>
            <div>
              <i />
            </div>
          </div>
          <div className="confidence">
            <strong>89.3%</strong>
            <span>Retrieval relevance</span>
            <div>
              <i style={{ width: '89.3%' }} />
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

