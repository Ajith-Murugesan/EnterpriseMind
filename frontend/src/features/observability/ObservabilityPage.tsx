import { useQuery } from '@tanstack/react-query'

import { Icon } from '../../components/common/Icon'
import {
  getEvaluationReport,
  getObservabilityOverview,
  listObservabilityTraces,
} from './observability-service'

function formatMetric(value: number, unit: string) {
  if (unit === 'ratio') {
    return `${(value * 100).toFixed(1)}%`
  }
  return `${Math.round(value).toLocaleString()} ${unit}`
}

export function ObservabilityPage() {
  const overview = useQuery({
    queryKey: ['observability', 'overview'],
    queryFn: getObservabilityOverview,
    refetchInterval: 30000,
  })
  const traces = useQuery({
    queryKey: ['observability', 'traces'],
    queryFn: listObservabilityTraces,
    refetchInterval: 30000,
  })
  const evaluation = useQuery({
    queryKey: ['observability', 'evaluation'],
    queryFn: getEvaluationReport,
  })
  const isError = overview.isError || traces.isError || evaluation.isError

  return (
    <div className="page observability-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">System operations</div>
          <h1>Observability &amp; evaluation</h1>
          <p>Dependency health, threshold alerts, correlated AI traces, and deterministic quality gates.</p>
        </div>
        <button
          className="secondary-button"
          type="button"
          disabled={overview.isFetching || traces.isFetching}
          onClick={() => {
            void Promise.all([overview.refetch(), traces.refetch(), evaluation.refetch()])
          }}
        >
          <Icon name="refresh" /> Refresh
        </button>
      </header>

      {isError ? (
        <div className="observability-error">
          <Icon name="warning" />
          <div><strong>Operational data is unavailable</strong><p>Confirm the API and database are ready, then retry.</p></div>
        </div>
      ) : null}

      <section className="observability-status-grid" aria-label="Dependency health">
        {Object.entries(overview.data?.dependencies ?? {}).map(([name, dependency]) => (
          <article className="observability-status-card" key={name}>
            <span className={`health-dot ${dependency.status}`} />
            <div>
              <strong>{name.replaceAll('_', ' ')}</strong>
              <p>{dependency.detail ?? 'Connected and responding normally.'}</p>
            </div>
            <b className={`status-pill ${dependency.status}`}>{dependency.status}</b>
          </article>
        ))}
      </section>

      <div className="observability-layout">
        <section className="observability-panel">
          <div className="panel-heading"><div><span>Service indicators</span><h2>Last 24 hours</h2></div><Icon name="activity" /></div>
          <div className="observability-metrics">
            {overview.data?.metrics.map((metric) => (
              <article key={metric.name}>
                <span>{metric.name}</span>
                <strong>{formatMetric(metric.value, metric.unit)}</strong>
                <small className={metric.status}>{metric.status}</small>
              </article>
            ))}
          </div>
        </section>
        <section className="observability-panel">
          <div className="panel-heading"><div><span>Action required</span><h2>Active alerts</h2></div><Icon name="warning" /></div>
          <div className="alert-stack">
            {overview.data?.alerts.map((alert) => (
              <article className={`operations-alert ${alert.severity}`} key={alert.code}>
                <strong>{alert.title}</strong>
                <p>{alert.detail}</p>
                <a href={alert.runbook} target="_blank" rel="noreferrer">Open runbook</a>
              </article>
            ))}
            {!overview.data?.alerts.length ? <div className="healthy-empty"><Icon name="check" /><span>No active threshold alerts</span></div> : null}
          </div>
        </section>
      </div>

      <section className="observability-panel trace-panel">
        <div className="panel-heading"><div><span>Cross-layer correlation</span><h2>Recent traces</h2></div><small>Sanitized metadata only</small></div>
        <div className="trace-table-wrap">
          <table className="trace-table">
            <thead><tr><th>Trace</th><th>Started</th><th>Activity</th><th>Duration</th><th>Status</th></tr></thead>
            <tbody>
              {traces.data?.map((trace) => (
                <tr key={trace.trace_id}>
                  <td><code>{trace.trace_id.slice(0, 12)}</code></td>
                  <td>{new Date(trace.started_at).toLocaleString()}</td>
                  <td>{trace.model_calls} model · {trace.tool_calls} tool · {trace.workflow_runs} workflow</td>
                  <td>{trace.duration_ms === null ? '—' : `${Math.round(trace.duration_ms)} ms`}</td>
                  <td><span className={`status-pill ${trace.status}`}>{trace.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!traces.data?.length ? <div className="healthy-empty"><Icon name="activity" /><span>New correlated traces will appear here.</span></div> : null}
        </div>
      </section>

      <section className="observability-panel evaluation-panel">
        <div className="panel-heading">
          <div><span>{evaluation.data?.dataset_version ?? 'Evaluation suite'}</span><h2>Deterministic quality gates</h2></div>
          <b className={`status-pill ${evaluation.data?.passed ? 'ok' : 'critical'}`}>{evaluation.data?.passed ? 'passed' : 'failed'}</b>
        </div>
        <div className="evaluation-grid">
          {evaluation.data?.metrics.map((metric) => (
            <article key={metric.name}>
              <Icon name={metric.passed ? 'check' : 'warning'} />
              <div><strong>{metric.name.replaceAll('_', ' ')}</strong><p>{metric.value.toFixed(3)} / gate {metric.threshold}</p></div>
            </article>
          ))}
        </div>
      </section>
    </div>
  )
}
