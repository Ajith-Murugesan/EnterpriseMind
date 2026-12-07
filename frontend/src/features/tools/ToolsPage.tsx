import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'

import { Icon } from '../../components/common/Icon'
import { useAuthStore } from '../auth/auth-store'
import {
  executeTool,
  listToolExecutions,
  listTools,
  resumeToolExecution,
  type ToolDefinition,
  type ToolExecution,
} from './tool-service'

const samples: Record<string, Record<string, unknown>> = {
  get_order_status: { order_id: 'ORD-1024' },
  get_customer_details: { customer_id: 'CUS-1001', include_contact: false },
  create_support_ticket: {
    issue: 'Customer reports a delayed delivery requiring investigation.',
    priority: 'NORMAL',
    customer_id: 'CUS-1001',
  },
  search_company_policy: {
    question: 'When does a delayed order qualify for a refund?',
  },
  draft_customer_email: {
    customer_id: 'CUS-1001',
    subject: 'Update on your delayed order',
    grounding_references: [
      {
        reference_id: 'tool:paste-completed-execution-id',
        fact: 'Paste an exact verified fact from that execution result.',
      },
    ],
  },
  mark_email_draft_ready: { draft_id: 'paste-draft-id-here' },
}

function displayName(name: string) {
  return name
    .split('_')
    .map((word) => word[0].toUpperCase() + word.slice(1))
    .join(' ')
}

export function ToolsPage() {
  const queryClient = useQueryClient()
  const canApprove = useAuthStore((state) => state.hasPermission('approval:review'))
  const userId = useAuthStore((state) => state.user?.id)
  const tools = useQuery({ queryKey: ['tools', 'catalog'], queryFn: listTools })
  const history = useQuery({ queryKey: ['tools', 'history'], queryFn: listToolExecutions })
  const [selected, setSelected] = useState<ToolDefinition | null>(null)
  const [argumentsText, setArgumentsText] = useState('{}')
  const [localError, setLocalError] = useState<string | null>(null)
  const [latest, setLatest] = useState<ToolExecution | null>(null)

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['tools', 'history'] })
  }
  const execute = useMutation({
    mutationFn: ({ name, payload }: { name: string; payload: Record<string, unknown> }) =>
      executeTool(name, payload),
    onSuccess: async (result) => {
      setLatest(result)
      setLocalError(null)
      await refresh()
    },
    onError: (error) => setLocalError(error.message),
  })
  const resume = useMutation({
    mutationFn: resumeToolExecution,
    onSuccess: async (result) => {
      setLatest(result)
      setLocalError(null)
      await refresh()
    },
    onError: (error) => setLocalError(error.message),
  })

  const metrics = useMemo(() => {
    const items = history.data?.items ?? []
    return {
      completed: items.filter((item) => item.status === 'completed').length,
      waiting: items.filter((item) => item.status === 'awaiting_approval').length,
      failed: items.filter((item) =>
        ['failed', 'blocked', 'timed_out'].includes(item.status),
      ).length,
    }
  }, [history.data])

  const choose = (tool: ToolDefinition) => {
    setSelected(tool)
    setArgumentsText(JSON.stringify(samples[tool.name] ?? {}, null, 2))
    setLocalError(null)
    setLatest(null)
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!selected) return
    try {
      const payload = JSON.parse(argumentsText) as Record<string, unknown>
      execute.mutate({ name: selected.name, payload })
    } catch {
      setLocalError('Arguments must be a valid JSON object.')
    }
  }

  return (
    <div className="page tools-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Governed operations</div>
          <h1>Business tools</h1>
          <p>Execute controlled simulations with authorization, approval, and immutable audit history.</p>
        </div>
      </header>

      <section className="metric-grid document-metrics tools-metrics">
        <article className="metric-card metric-card--cyan">
          <Icon name="tools" />
          <strong>{tools.data?.length ?? 0}</strong>
          <span>Available tools</span>
        </article>
        <article className="metric-card metric-card--lime">
          <Icon name="check" />
          <strong>{metrics.completed}</strong>
          <span>Completed attempts</span>
        </article>
        <article className="metric-card metric-card--orange">
          <Icon name="clock" />
          <strong>{metrics.waiting}</strong>
          <span>Waiting for approval</span>
        </article>
        <article className="metric-card metric-card--red">
          <Icon name="warning" />
          <strong>{metrics.failed}</strong>
          <span>Blocked or failed</span>
        </article>
      </section>

      <section className="tool-catalog" aria-label="Available business tools">
        {tools.data?.map((tool) => (
          <button
            type="button"
            className={`tool-card${selected?.name === tool.name ? ' active' : ''}`}
            onClick={() => choose(tool)}
            key={tool.name}
          >
            <span className="tool-symbol"><Icon name="tools" /></span>
            <span>
              <strong>{displayName(tool.name)}</strong>
              <small>{tool.description}</small>
            </span>
            <span className={`tool-effect ${tool.side_effect}`}>{tool.side_effect}</span>
          </button>
        ))}
      </section>

      {selected ? (
        <section className="tool-run-card">
          <header>
            <div>
              <span className="page-kicker">Version {selected.version}</span>
              <h2>{displayName(selected.name)}</h2>
            </div>
            <span className="grounded-chip">
              <Icon name="shield" /> {selected.approval_policy} approval
            </span>
          </header>
          <form onSubmit={submit}>
            <label>
              Arguments
              <textarea
                value={argumentsText}
                onChange={(event) => setArgumentsText(event.target.value)}
                spellCheck={false}
                aria-label="Tool arguments"
              />
            </label>
            <div className="tool-run-actions">
              <small>Inputs are schema validated and sanitized before audit storage.</small>
              <button className="accent-button" type="submit" disabled={execute.isPending}>
                {execute.isPending ? 'Executing…' : 'Execute tool'}
              </button>
            </div>
          </form>
          {localError ? <div className="document-notice warning">{localError}</div> : null}
          {latest ? (
            <div className={`tool-result ${latest.status}`}>
              <strong>{latest.status.replaceAll('_', ' ')}</strong>
              <span>
                {latest.error_detail ??
                  (latest.status === 'awaiting_approval'
                    ? 'A different authorized reviewer must approve this execution.'
                    : JSON.stringify(latest.result, null, 2))}
              </span>
            </div>
          ) : null}
        </section>
      ) : null}

      <section className="document-table-card tool-history">
        <header className="card-heading">
          <div>
            <h2>Execution history</h2>
            <p>Successful, failed, blocked, timed-out, and approval-paused attempts.</p>
          </div>
          <span>{history.data?.total ?? 0} attempts</span>
        </header>
        <div className="document-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tool</th>
                <th>Side effect</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Started</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {history.data?.items.map((executionItem) => (
                <tr key={executionItem.id}>
                  <td><strong>{displayName(executionItem.tool_name)}</strong></td>
                  <td><span className={`tool-effect ${executionItem.side_effect}`}>{executionItem.side_effect}</span></td>
                  <td><span className={`document-status ${executionItem.status}`}>{executionItem.status.replaceAll('_', ' ')}</span></td>
                  <td>{executionItem.duration_ms ? `${Math.round(executionItem.duration_ms)} ms` : '—'}</td>
                  <td>{new Date(executionItem.started_at).toLocaleString()}</td>
                  <td>
                    {executionItem.status === 'awaiting_approval' &&
                    canApprove &&
                    executionItem.caller_user_id !== userId ? (
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => resume.mutate(executionItem.id)}
                        disabled={resume.isPending}
                      >
                        Approve
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
