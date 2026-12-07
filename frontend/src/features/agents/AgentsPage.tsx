import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import type { ApiProblem } from '../auth/auth-types'
import {
  listAgentExecutions,
  startAgentExecution,
  type AgentStatus,
  type StartAgentExecution,
} from './agent-service'

const activeStatuses: AgentStatus[] = ['starting', 'running', 'waiting_approval']

const agents = [
  {
    name: 'Knowledge Agent',
    description: 'Grounded research & citations',
    icon: 'knowledge' as const,
    tone: 'cyan',
  },
  {
    name: 'Operations Agent',
    description: 'Orders, customers & tools',
    icon: 'tools' as const,
    tone: 'violet',
  },
  {
    name: 'Analysis Agent',
    description: 'Evidence comparison & decisions',
    icon: 'analytics' as const,
    tone: 'orange',
  },
]

function formatDuration(milliseconds: number | null) {
  if (milliseconds === null) return '—'
  if (milliseconds < 1000) return `${Math.round(milliseconds)} ms`
  return `${(milliseconds / 1000).toFixed(1)}s`
}

function titleCase(value: string) {
  return value
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function AgentsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [composerOpen, setComposerOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [workflowFilter, setWorkflowFilter] = useState('all')
  const [request, setRequest] = useState(
    "Investigate the delayed order complaint for ORD-1024, check the applicable refund policy, and prepare a resolution report.",
  )
  const [workflowType, setWorkflowType] =
    useState<StartAgentExecution['workflow_type']>('auto')
  const [priority, setPriority] = useState<StartAgentExecution['priority']>('normal')
  const [localError, setLocalError] = useState<string | null>(null)

  const executions = useQuery({
    queryKey: ['agents', 'executions'],
    queryFn: listAgentExecutions,
    refetchInterval: (query) => {
      const data = query.state.data
      return !data || data.items.some((item) => activeStatuses.includes(item.status))
        ? 2000
        : false
    },
  })
  const start = useMutation({
    mutationFn: startAgentExecution,
    onSuccess: async (execution) => {
      await queryClient.invalidateQueries({ queryKey: ['agents'] })
      void navigate(`/agents/${execution.id}`)
    },
    onError: (error) => {
      const detail = axios.isAxiosError<ApiProblem>(error)
        ? error.response?.data.detail
        : undefined
      setLocalError(detail ?? 'The workflow request could not be started.')
    },
  })

  const items = useMemo(() => executions.data?.items ?? [], [executions.data?.items])
  const filtered = items.filter((item) => {
    const matchesSearch = `${item.display_id} ${item.request} ${item.intent ?? ''}`
      .toLowerCase()
      .includes(search.toLowerCase())
    return (
      matchesSearch &&
      (statusFilter === 'all' || item.status === statusFilter) &&
      (workflowFilter === 'all' || item.workflow_type === workflowFilter)
    )
  })
  const metrics = useMemo(() => {
    const completed = items.filter((item) => item.status === 'completed')
    const durations = completed
      .map((item) => item.duration_ms)
      .filter((value): value is number => value !== null)
    return {
      running: items.filter((item) => ['starting', 'running'].includes(item.status)).length,
      completed: completed.length,
      waiting: items.filter((item) => item.status === 'waiting_approval').length,
      median: durations.length
        ? durations.sort((a, b) => a - b)[Math.floor(durations.length / 2)]
        : null,
    }
  }, [items])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setLocalError(null)
    start.mutate({
      request,
      workflow_type: workflowType,
      priority,
    })
  }

  return (
    <div className="page agents-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Agent operations</div>
          <h1>Agent runs</h1>
          <p>Monitor how specialist AI agents plan, collaborate, and complete business work.</p>
        </div>
        <button className="accent-button" type="button" onClick={() => setComposerOpen(true)}>
          <Icon name="play" /> Start workflow
        </button>
      </header>

      <section className="metric-grid agent-metrics">
        <article className="metric-card metric-card--cyan">
          <Icon name="agents" />
          <strong>{metrics.running}</strong>
          <span>Running now</span>
        </article>
        <article className="metric-card metric-card--lime">
          <Icon name="check" />
          <strong>{metrics.completed}</strong>
          <span>Completed</span>
        </article>
        <article className="metric-card metric-card--orange">
          <Icon name="clock" />
          <strong>{metrics.waiting}</strong>
          <span>Waiting for approval</span>
        </article>
        <article className="metric-card metric-card--violet">
          <Icon name="activity" />
          <strong>{formatDuration(metrics.median)}</strong>
          <span>Median duration</span>
        </article>
      </section>

      <section className="agent-catalog">
        {agents.map((agent) => (
          <article className={`agent-card agent-card--${agent.tone}`} key={agent.name}>
            <div className="agent-head">
              <span className="agent-symbol"><Icon name={agent.icon} /></span>
              <span>
                <h3>{agent.name}</h3>
                <p>{agent.description}</p>
              </span>
            </div>
            <div className="agent-card-footer">
              <span>{items.filter((item) => item.route.includes(agent.name.split(' ')[0].toLowerCase())).length} runs</span>
              <span className="document-status ready">Active</span>
            </div>
          </article>
        ))}
      </section>

      <div className="agent-toolbar">
        <label className="document-search">
          <Icon name="search" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search executions"
          />
        </label>
        <select value={workflowFilter} onChange={(event) => setWorkflowFilter(event.target.value)}>
          <option value="all">All workflows</option>
          <option value="complaint_investigation">Complaint investigation</option>
          <option value="order_lookup">Order lookup</option>
          <option value="support_ticket">Support ticket</option>
          <option value="auto">Supervisor routed</option>
        </select>
        <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
          <option value="all">All statuses</option>
          <option value="running">Running</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <section className="document-table-card agent-table">
        <div className="document-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Execution</th>
                <th>Workflow</th>
                <th>Route</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Started</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((execution) => (
                <tr key={execution.id}>
                  <td><Link className="agent-run-link" to={`/agents/${execution.id}`}>{execution.display_id}</Link></td>
                  <td><strong>{titleCase(execution.intent ?? execution.workflow_type)}</strong><small>{execution.request}</small></td>
                  <td><span className="agent-route-chip">{execution.route.map(titleCase).join(' → ') || 'Supervisor planning'}</span></td>
                  <td><span className={`document-status ${execution.status}`}>{titleCase(execution.status)}</span></td>
                  <td>{formatDuration(execution.duration_ms)}</td>
                  <td>{new Date(execution.created_at).toLocaleString()}</td>
                  <td><Link className="icon-button" aria-label={`Open ${execution.display_id}`} to={`/agents/${execution.id}`}><Icon name="arrow" /></Link></td>
                </tr>
              ))}
              {!filtered.length ? (
                <tr><td className="agent-empty" colSpan={7}>No agent executions match these filters.</td></tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>

      {composerOpen ? (
        <div className="agent-modal-backdrop" role="presentation">
          <form className="agent-modal" onSubmit={submit}>
            <header>
              <div>
                <span className="page-kicker">Supervisor workflow</span>
                <h2>Start a new workflow</h2>
              </div>
              <button className="icon-button" type="button" aria-label="Close" onClick={() => setComposerOpen(false)}>
                <Icon name="close" />
              </button>
            </header>
            <label>
              What should EnterpriseMind accomplish?
              <textarea value={request} onChange={(event) => setRequest(event.target.value)} />
            </label>
            <div className="agent-modal-row">
              <label>
                Workflow
                <select value={workflowType} onChange={(event) => setWorkflowType(event.target.value as StartAgentExecution['workflow_type'])}>
                  <option value="auto">Let Supervisor decide</option>
                  <option value="complaint_investigation">Complaint investigation</option>
                  <option value="order_lookup">Order lookup</option>
                  <option value="support_ticket">Support ticket</option>
                </select>
              </label>
              <label>
                Execution priority
                <select value={priority} onChange={(event) => setPriority(event.target.value as StartAgentExecution['priority'])}>
                  <option value="normal">Normal</option>
                  <option value="high">High</option>
                </select>
              </label>
            </div>
            <div className="document-notice">
              <Icon name="shield" />
              <span>The Supervisor plans a bounded route. Sensitive actions pause for human approval.</span>
            </div>
            {localError ? <div className="document-notice warning">{localError}</div> : null}
            <footer>
              <button className="secondary-button" type="button" onClick={() => setComposerOpen(false)}>Cancel</button>
              <button className="accent-button" type="submit" disabled={start.isPending}>
                <Icon name="play" /> {start.isPending ? 'Starting…' : 'Start workflow'}
              </button>
            </footer>
          </form>
        </div>
      ) : null}
    </div>
  )
}
