import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { Icon } from '../../components/common/Icon'
import {
  downloadAnalytics,
  getAgentAnalytics,
  getLlmUsage,
  getRagAnalytics,
} from './analytics-service'

type AnalyticsTab = 'overview' | 'llm' | 'agents' | 'rag'

function formatDuration(value: number | null) {
  if (value === null) return 'Unavailable'
  return value >= 1000 ? `${(value / 1000).toFixed(1)}s` : `${Math.round(value)}ms`
}

function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function AnalyticsPage() {
  const [tab, setTab] = useState<AnalyticsTab>('overview')
  const [days, setDays] = useState(30)
  const llm = useQuery({
    queryKey: ['analytics', 'llm', days],
    queryFn: () => getLlmUsage(days),
    enabled: tab === 'overview' || tab === 'llm',
  })
  const agents = useQuery({
    queryKey: ['analytics', 'agents', days],
    queryFn: () => getAgentAnalytics(days),
    enabled: tab === 'overview' || tab === 'agents',
  })
  const rag = useQuery({
    queryKey: ['analytics', 'rag', days],
    queryFn: () => getRagAnalytics(days),
    enabled: tab === 'overview' || tab === 'rag',
  })
  const requestCount = llm.data?.totals.requests?.value ?? null
  const completedCount = llm.data?.models.reduce((total, item) => total + item.completed, 0) ?? 0
  const successRate = requestCount ? (completedCount / requestCount) * 100 : null
  const inputTokens = llm.data?.totals.input_tokens?.value
  const outputTokens = llm.data?.totals.output_tokens?.value
  const totalTokens =
    inputTokens == null || outputTokens == null ? null : inputTokens + outputTokens
  const executionCount = agents.data?.statuses.reduce((total, item) => total + item.count, 0) ?? 0
  const completedExecutions =
    agents.data?.statuses.find((item) => item.status === 'completed')?.count ?? 0
  const workflowSuccess = executionCount ? (completedExecutions / executionCount) * 100 : null
  const maxDailyRequests = Math.max(...(llm.data?.daily.map((item) => item.count) ?? [1]), 1)

  return (
    <div className="page analytics-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Operational intelligence</div>
          <h1>Analytics</h1>
          <p>Understand adoption, model performance, agent reliability, and knowledge quality.</p>
        </div>
        <div className="page-actions">
          <button className="secondary-button" type="button" onClick={() => void downloadAnalytics(tab === 'overview' ? 'llm' : tab, days)}>
            <Icon name="upload" /> Export CSV
          </button>
          <select aria-label="Analytics date range" value={days} onChange={(event) => setDays(Number(event.target.value))}>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
        </div>
      </header>

      <nav className="analytics-tabs" aria-label="Analytics views">
        {(['overview', 'llm', 'agents', 'rag'] as AnalyticsTab[]).map((item) => (
          <button className={tab === item ? 'active' : ''} type="button" onClick={() => setTab(item)} key={item}>
            {item === 'overview' ? 'Overview' : item === 'llm' ? 'LLM usage' : item === 'rag' ? 'RAG quality' : 'Agents'}
          </button>
        ))}
      </nav>

      {tab === 'overview' ? (
        <>
          <section className="analytics-overview-metrics">
            {[
              ['brain', 'cyan', requestCount == null ? 'Unavailable' : requestCount.toLocaleString(), 'LLM requests'],
              ['activity', 'violet', formatDuration(llm.data?.totals.median_latency?.value ?? null), 'Median latency'],
              ['check', 'lime', workflowSuccess == null ? 'Unavailable' : `${workflowSuccess.toFixed(1)}%`, 'Workflow success'],
              ['warning', 'orange', `${((rag.data?.unsupported_rate ?? 0) * 100).toFixed(1)}%`, 'Unsupported queries'],
            ].map(([icon, tone, value, label]) => (
              <article className={`metric-card metric-card--${tone}`} key={label}>
                <Icon name={icon as 'brain' | 'activity' | 'check' | 'warning'} />
                <strong>{value}</strong>
                <span>{label}</span>
              </article>
            ))}
          </section>
          <section className="analytics-overview-grid">
            <article className="analytics-panel analytics-activity-panel">
              <header><div><h2>AI activity</h2><span>Requests by day</span></div><span className="analytics-legend">■ LLM requests</span></header>
              <div className="analytics-bar-chart" role="img" aria-label="Daily LLM request volume">
                {llm.data?.daily.map((item) => (
                  <div className="analytics-bar-column" key={item.date}>
                    <span>{item.count}</span>
                    <i style={{ height: `${Math.max((item.count / maxDailyRequests) * 100, 4)}%` }} />
                    <small>{new Date(`${item.date}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short' })}</small>
                  </div>
                ))}
                {!llm.data?.daily.length ? <p className="empty-copy">No request activity in this range.</p> : null}
              </div>
            </article>
            <article className="analytics-panel">
              <header><h2>Workflow outcomes</h2></header>
              <div className="status-distribution">
                {agents.data?.statuses.map((item) => <div key={item.status}><span>{titleCase(item.status)}</span><strong>{item.count}</strong></div>)}
                {!agents.data?.statuses.length ? <p className="empty-copy">No workflow outcomes in this range.</p> : null}
              </div>
            </article>
          </section>
          <section className="analytics-overview-grid analytics-overview-grid--equal">
            <article className="analytics-panel">
              <header><h2>Model performance</h2></header>
              <div className="document-table-wrap">
                <table>
                  <thead><tr><th>Model</th><th>Requests</th><th>Latency</th><th>Failures</th></tr></thead>
                  <tbody>
                    {llm.data?.models.map((row) => <tr key={row.model}><td><strong>{row.model}</strong></td><td>{row.requests}</td><td>{formatDuration(row.median_latency_ms)}</td><td>{row.failed}</td></tr>)}
                    {!llm.data?.models.length ? <tr><td className="agent-empty" colSpan={4}>No model performance data is available.</td></tr> : null}
                  </tbody>
                </table>
              </div>
            </article>
            <article className="analytics-panel">
              <header><h2>Knowledge health</h2></header>
              <div className="status-distribution">
                <div><span>Context relevance</span><strong>{rag.data?.average_relevance?.toFixed(2) ?? 'Unavailable'}</strong></div>
                <div><span>Source references</span><strong>{rag.data?.source_references ?? 0}</strong></div>
                <div><span>Unsupported questions</span><strong>{rag.data?.unsupported_count ?? 0}</strong></div>
              </div>
            </article>
          </section>
        </>
      ) : null}

      {tab === 'llm' ? (
        <>
          <section className="analytics-metrics">
            {[
              ['Requests', requestCount],
              ['Success rate', successRate, '%'],
              ['Median latency', llm.data?.totals.median_latency?.value, 'ms'],
              ['Total tokens', totalTokens],
            ].map(([label, value, unit]) => (
              <article key={label}>
                <span>{label}</span>
                <strong>{value == null ? 'Unavailable' : `${Number(value).toLocaleString()}${unit ?? ''}`}</strong>
              </article>
            ))}
          </section>
          <section className="analytics-panel">
            <header><h2>Usage by model</h2><span>Authorized operational metadata only</span></header>
            <div className="document-table-wrap">
              <table>
                <thead><tr><th>Model</th><th>Requests</th><th>Completed</th><th>Failed</th><th>Median latency</th><th>Tokens</th></tr></thead>
                <tbody>
                  {llm.data?.models.map((row) => (
                    <tr key={row.model}><td><strong>{row.model}</strong></td><td>{row.requests}</td><td>{row.completed}</td><td>{row.failed}</td><td>{formatDuration(row.median_latency_ms)}</td><td>{row.token_usage_available ? ((row.input_tokens ?? 0) + (row.output_tokens ?? 0)).toLocaleString() : 'Unavailable'}</td></tr>
                  ))}
                  {!llm.data?.models.length ? <tr><td colSpan={6} className="agent-empty">No model traces are available for this range.</td></tr> : null}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}

      {tab === 'agents' ? (
        <>
          <section className="analytics-metrics">
            {[['Median duration', formatDuration(agents.data?.median_duration_ms ?? null)], ['P95 duration', formatDuration(agents.data?.p95_duration_ms ?? null)], ['Average tool calls', agents.data?.average_tool_calls?.toFixed(1) ?? 'Unavailable'], ['Approval wait', formatDuration(agents.data?.average_approval_wait_ms ?? null)]].map(([label, value]) => <article key={label}><span>{label}</span><strong>{value}</strong></article>)}
          </section>
          <section className="analytics-split">
            <article className="analytics-panel"><header><h2>Execution status</h2></header><div className="status-distribution">{agents.data?.statuses.map((item) => <div key={item.status}><span>{titleCase(item.status)}</span><strong>{item.count}</strong></div>)}{!agents.data?.statuses.length ? <p className="empty-copy">No executions in this range.</p> : null}</div></article>
            <article className="analytics-panel"><header><h2>Recent exceptions</h2></header>{agents.data?.failures.map((item) => <div className="analytics-exception" key={item.id}><strong>{item.display_id}</strong><span>{titleCase(item.workflow_type)} · {titleCase(item.status)}</span></div>)}{!agents.data?.failures.length ? <p className="empty-copy">No failed or interrupted executions.</p> : null}</article>
          </section>
        </>
      ) : null}

      {tab === 'rag' ? (
        <>
          <section className="analytics-metrics">
            {[['Grounded queries', rag.data?.total_queries ?? 0], ['Unsupported rate', `${((rag.data?.unsupported_rate ?? 0) * 100).toFixed(1)}%`], ['Average relevance', rag.data?.average_relevance?.toFixed(2) ?? 'Unavailable'], ['Source references', rag.data?.source_references ?? 0]].map(([label, value]) => <article key={label}><span>{label}</span><strong>{value}</strong></article>)}
          </section>
          <section className="analytics-split">
            <article className="analytics-panel"><header><h2>Answer outcomes</h2></header><div className="status-distribution">{rag.data?.outcomes.map((item) => <div key={item.outcome}><span>{titleCase(item.outcome)}</span><strong>{item.count}</strong></div>)}{!rag.data?.outcomes.length ? <p className="empty-copy">No grounded answers in this range.</p> : null}</div></article>
            <article className="analytics-panel knowledge-health"><Icon name="shield" /><h2>Privacy-safe knowledge health</h2><p>{rag.data?.privacy_note ?? 'Only aggregate, authorized retrieval signals are shown.'}</p><small>Median response latency: {formatDuration(rag.data?.median_latency_ms ?? null)}</small></article>
          </section>
        </>
      ) : null}
    </div>
  )
}
