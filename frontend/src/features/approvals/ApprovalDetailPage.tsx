import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { useAuthStore } from '../auth/auth-store'
import { decideApproval, getApproval } from './approval-service'

function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function ApprovalDetailPage() {
  const { approvalId = '' } = useParams()
  const queryClient = useQueryClient()
  const userId = useAuthStore((state) => state.user?.id)
  const [comment, setComment] = useState('')
  const [localError, setLocalError] = useState<string | null>(null)
  const approval = useQuery({
    queryKey: ['approvals', 'detail', approvalId],
    queryFn: () => getApproval(approvalId),
    refetchOnWindowFocus: false,
  })
  const decision = useMutation({
    mutationFn: (value: 'approve' | 'reject') => {
      if (!approval.data) throw new Error('Approval is unavailable.')
      return decideApproval(approvalId, value, approval.data.version, comment)
    },
    onSuccess: async () => {
      setLocalError(null)
      await queryClient.invalidateQueries({ queryKey: ['approvals'] })
    },
    onError: (error) => setLocalError(error.message),
  })
  const item = approval.data

  if (approval.isLoading) return <main className="session-loading">Loading approval…</main>
  if (!item) {
    return (
      <div className="page">
        <div className="document-notice warning">This approval is unavailable.</div>
        <Link className="secondary-button" to="/approvals">Return to approvals</Link>
      </div>
    )
  }

  const pending = item.status === 'pending'
  const selfApproval = item.requires_separation && item.requester_user_id === userId

  return (
    <div className="page narrow-page approval-detail-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Approval {item.display_id}</div>
          <h1>Review {titleCase(item.action_type)}</h1>
          <p>Requested by {item.requester_name} · Expires {new Date(item.expires_at).toLocaleString()}</p>
        </div>
        <Link className="secondary-button" to="/approvals">All approvals</Link>
      </header>

      <section className={`approval-hero ${item.status}`}>
        <span className="approval-symbol"><Icon name="approvals" /></span>
        <div>
          <div className="approval-hero-title">
            <h2>{pending ? 'Your decision is required' : `Approval is ${item.status}`}</h2>
            <span className={`document-status ${item.status}`}>{titleCase(item.status)}</span>
          </div>
          <p>{pending ? 'The proposed action is paused and cannot execute without an authorized decision.' : item.decision_comment ?? item.failure_detail ?? 'The immutable decision is recorded below.'}</p>
        </div>
        <span className={`approval-risk ${item.risk_level}`}>{titleCase(item.risk_level)} risk</span>
      </section>

      <section className="approval-detail-grid">
        <div>
          <article className="content-card approval-action-card">
            <header>
              <div>
                <span className="page-kicker">Exact proposed action</span>
                <h2>{titleCase(item.action_type)}</h2>
              </div>
              <span className="agent-route-chip">Version {item.version}</span>
            </header>
            <p>{item.action_description}</p>
            <dl className="approval-payload">
              {Object.entries(item.sanitized_payload).map(([key, value]) => (
                <div key={key}>
                  <dt>{titleCase(key)}</dt>
                  <dd>{typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value)}</dd>
                </div>
              ))}
            </dl>
            <div className="document-notice">
              <Icon name="shield" />
              <span>The payload hash is verified again immediately before execution.</span>
            </div>
          </article>

          <article className="content-card approval-comment-card">
            <label>
              Decision note {pending ? '(optional)' : ''}
              <textarea
                value={pending ? comment : item.decision_comment ?? ''}
                onChange={(event) => setComment(event.target.value)}
                placeholder="Add context for the requester or audit history…"
                disabled={!pending}
              />
            </label>
          </article>
        </div>

        <aside>
          <article className="content-card">
            <header><h2>Immutable history</h2></header>
            <div className="approval-events">
              {item.events.map((event) => (
                <div key={event.id}>
                  <span className={`approval-event-dot ${event.event_type}`} />
                  <strong>{titleCase(event.event_type)}</strong>
                  <small>{event.actor_name} · {new Date(event.created_at).toLocaleString()}</small>
                </div>
              ))}
            </div>
          </article>
          {item.workflow_id ? (
            <Link className="content-card approval-workflow-link" to={`/agents/${item.workflow_id}`}>
              <Icon name="agents" />
              <span><strong>Linked workflow</strong><small>Open the paused execution trace</small></span>
              <Icon name="arrow" />
            </Link>
          ) : null}
          <div className="document-notice warning">
            <Icon name="warning" />
            <span>Approval executes only this reviewed action. It cannot authorize changed payloads.</span>
          </div>
        </aside>
      </section>

      {selfApproval && pending ? (
        <div className="document-notice warning approval-self-warning">
          <Icon name="shield" />
          <span>You requested this action. A different authorized reviewer must decide it.</span>
        </div>
      ) : null}
      {localError ? <div className="document-notice warning">{localError}</div> : null}
      {pending ? (
        <div className="approval-decision-bar">
          <button className="secondary-button" type="button" disabled={selfApproval || decision.isPending} onClick={() => decision.mutate('reject')}>
            <Icon name="close" /> Reject
          </button>
          <button className="success-button" type="button" disabled={selfApproval || decision.isPending} onClick={() => decision.mutate('approve')}>
            <Icon name="check" /> {decision.isPending ? 'Recording…' : 'Approve action'}
          </button>
        </div>
      ) : null}
    </div>
  )
}
