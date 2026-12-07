import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { Icon, type IconName } from '../../components/common/Icon'
import {
  cancelAgentExecution,
  getAgentExecution,
  resumeAgentExecution,
  type AgentStatus,
} from './agent-service'

const terminalStatuses: AgentStatus[] = ['completed', 'failed', 'cancelled', 'timed_out']
const nodeIcons: Record<string, IconName> = {
  supervisor: 'brain',
  operations: 'tools',
  knowledge: 'knowledge',
  research: 'search',
  analysis: 'analytics',
  report: 'reports',
  final: 'check',
}

function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function AgentDetailPage() {
  const { executionId = '' } = useParams()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<'timeline' | 'state' | 'logs'>('timeline')
  const execution = useQuery({
    queryKey: ['agents', 'execution', executionId],
    queryFn: () => getAgentExecution(executionId),
    refetchInterval: (query) => {
      const data = query.state.data
      return !data || !terminalStatuses.includes(data.status) ? 1500 : false
    },
  })
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['agents'] })
  }
  const cancel = useMutation({
    mutationFn: cancelAgentExecution,
    onSuccess: refresh,
  })
  const resume = useMutation({
    mutationFn: resumeAgentExecution,
    onSuccess: refresh,
  })
  const item = execution.data

  if (execution.isLoading) return <main className="session-loading">Loading execution…</main>
  if (!item) {
    return (
      <div className="page">
        <div className="document-notice warning">This execution is unavailable.</div>
        <Link className="secondary-button" to="/agents">Return to Agent runs</Link>
      </div>
    )
  }

  const completedNodes = new Set(item.checkpoints.map((checkpoint) => checkpoint.node))
  const progress = item.route.length
    ? Math.min(100, Math.round((completedNodes.size / (item.route.length + 1)) * 100))
    : 0
  const canCancel = !terminalStatuses.includes(item.status)
  const canResume = ['failed', 'timed_out'].includes(item.status)

  return (
    <div className="page agent-detail-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Execution {item.display_id}</div>
          <h1>{titleCase(item.intent ?? item.workflow_type)}</h1>
          <p>{item.request}</p>
        </div>
        <div className="page-actions">
          <Link className="secondary-button" to="/agents">All runs</Link>
          {canResume ? (
            <button className="accent-button" type="button" disabled={resume.isPending} onClick={() => resume.mutate(item.id)}>
              <Icon name="refresh" /> Resume run
            </button>
          ) : null}
          {canCancel ? (
            <button className="danger-button" type="button" disabled={cancel.isPending} onClick={() => cancel.mutate(item.id)}>
              <Icon name="stop" /> Cancel run
            </button>
          ) : null}
        </div>
      </header>

      <section className={`agent-status-hero ${item.status}`}>
        <span className="agent-status-symbol"><Icon name={terminalStatuses.includes(item.status) ? 'check' : 'activity'} /></span>
        <div>
          <div className="agent-status-title">
            <h2>Workflow is {titleCase(item.status).toLowerCase()}</h2>
            <span className={`document-status ${item.status}`}>{titleCase(item.status)}</span>
          </div>
          <p>{item.state.final_response ?? item.route_reason ?? 'The Supervisor is preparing a bounded execution route.'}</p>
        </div>
        <div className="agent-progress">
          <span><i style={{ width: `${progress}%` }} /></span>
          <small>{item.checkpoints.length} checkpoints persisted</small>
        </div>
      </section>

      <section className="content-card agent-route-card">
        <header>
          <h2>Workflow route</h2>
          <span className="agent-route-chip">LangGraph · state v{item.state_version}</span>
        </header>
        <div className="workflow-map">
          {['supervisor', ...item.route].map((node) => {
            const done = completedNodes.has(node)
            const active = item.current_node === node && !terminalStatuses.includes(item.status)
            return (
              <article className={`workflow-node${done ? ' done' : ''}${active ? ' active' : ''}`} key={node}>
                <Icon name={nodeIcons[node] ?? 'agents'} />
                <strong>{titleCase(node)}</strong>
                <small>{done ? 'Checkpoint saved' : active ? 'In progress' : 'Queued'}</small>
              </article>
            )
          })}
        </div>
      </section>

      <section className="agent-detail-grid">
        <article className="content-card agent-timeline-card">
          <header>
            <h2>Execution timeline</h2>
            <div className="agent-tabs">
              {(['timeline', 'state', 'logs'] as const).map((value) => (
                <button className={tab === value ? 'active' : ''} type="button" onClick={() => setTab(value)} key={value}>
                  {titleCase(value)}
                </button>
              ))}
            </div>
          </header>
          {tab === 'timeline' ? (
            <div className="timeline">
              {item.checkpoints.map((checkpoint) => (
                <div className={`timeline-item ${checkpoint.status === 'completed' ? 'done' : checkpoint.status}`} key={checkpoint.id}>
                  <span className="timeline-dot" />
                  <h3>{titleCase(checkpoint.node)} checkpoint persisted</h3>
                  <p>{checkpoint.error_detail ?? `State version ${item.state_version} · ${new Date(checkpoint.created_at).toLocaleString()}`}</p>
                </div>
              ))}
            </div>
          ) : null}
          {tab === 'state' ? <pre className="agent-state-view">{JSON.stringify(item.state, null, 2)}</pre> : null}
          {tab === 'logs' ? (
            <div className="agent-log-list">
              {item.checkpoints.map((checkpoint) => (
                <code key={checkpoint.id}>#{checkpoint.sequence} {checkpoint.node} · {checkpoint.status}</code>
              ))}
              {item.error_detail ? <code className="error">{item.error_code}: {item.error_detail}</code> : null}
            </div>
          ) : null}
        </article>

        <aside className="agent-detail-aside">
          <article className="content-card">
            <header><h2>Execution details</h2></header>
            <dl className="agent-details-list">
              <div><dt>Started</dt><dd>{new Date(item.started_at ?? item.created_at).toLocaleString()}</dd></div>
              <div><dt>Tool calls</dt><dd>{item.state.tool_calls}</dd></div>
              <div><dt>Model calls</dt><dd>{item.state.model_calls}</dd></div>
              <div><dt>Priority</dt><dd>{titleCase(item.priority)}</dd></div>
              <div><dt>Checkpoint</dt><dd>{item.checkpoints.at(-1)?.sequence ?? 0}</dd></div>
            </dl>
          </article>
          <article className="content-card agent-evidence-summary">
            <header><h2>Evidence collected</h2></header>
            <strong>{item.state.evidence.length}</strong>
            <span>authorized evidence records</span>
            <div className="document-notice">
              <Icon name="shield" />
              <span>Tools and sources are authorization checked before execution.</span>
            </div>
          </article>
        </aside>
      </section>
    </div>
  )
}
