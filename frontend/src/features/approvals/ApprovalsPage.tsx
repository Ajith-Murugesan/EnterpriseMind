import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { listApprovals } from './approval-service'

interface ApprovalsPageProps {
  history?: boolean
}

function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function ApprovalsPage({ history = false }: ApprovalsPageProps) {
  const [search, setSearch] = useState('')
  const [actionFilter, setActionFilter] = useState('all')
  const scope = history ? 'history' : 'pending'
  const approvals = useQuery({
    queryKey: ['approvals', scope],
    queryFn: () => listApprovals(scope),
    refetchInterval: history ? false : 5000,
  })
  const items = useMemo(() => approvals.data?.items ?? [], [approvals.data?.items])
  const filtered = items.filter((item) => {
    const matchesSearch = `${item.display_id} ${item.action_description} ${item.requester_name}`
      .toLowerCase()
      .includes(search.toLowerCase())
    return matchesSearch && (actionFilter === 'all' || item.action_type === actionFilter)
  })
  const actionTypes = [...new Set(items.map((item) => item.action_type))]

  return (
    <div className="page approvals-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Human control</div>
          <h1>{history ? 'Approval history' : 'Pending approvals'}</h1>
          <p>
            {history
              ? 'Review immutable decisions and execution outcomes.'
              : 'Review sensitive AI-prepared actions before anything proceeds.'}
          </p>
        </div>
        <Link className="secondary-button" to={history ? '/approvals' : '/approvals/history'}>
          <Icon name="approvals" />
          {history ? 'Pending approvals' : 'View history'}
        </Link>
      </header>

      {!history && items.length ? (
        <div className="document-notice warning approval-attention">
          <Icon name="warning" />
          <span><strong>{items.length} {items.length === 1 ? 'item needs' : 'items need'} attention.</strong> Review the exact action before its expiry.</span>
        </div>
      ) : null}

      <div className="approval-toolbar">
        <label className="document-search">
          <Icon name="search" />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search approvals" />
        </label>
        <select value={actionFilter} onChange={(event) => setActionFilter(event.target.value)}>
          <option value="all">All action types</option>
          {actionTypes.map((action) => <option value={action} key={action}>{titleCase(action)}</option>)}
        </select>
      </div>

      <section className="document-table-card approval-table">
        <div className="document-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Request</th>
                <th>Proposed action</th>
                <th>Requested by</th>
                <th>Risk</th>
                <th>Status</th>
                <th>{history ? 'Decided' : 'Expires'}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((approval) => (
                <tr key={approval.id}>
                  <td><Link className="agent-run-link" to={`/approvals/${approval.id}`}>{approval.display_id}</Link></td>
                  <td><strong>{titleCase(approval.action_type)}</strong><small>{approval.action_description}</small></td>
                  <td>{approval.requester_name}</td>
                  <td><span className={`approval-risk ${approval.risk_level}`}>{titleCase(approval.risk_level)}</span></td>
                  <td><span className={`document-status ${approval.status}`}>{titleCase(approval.status)}</span></td>
                  <td>{new Date(history ? approval.decided_at ?? approval.created_at : approval.expires_at).toLocaleString()}</td>
                  <td><Link className="icon-button" aria-label={`Open ${approval.display_id}`} to={`/approvals/${approval.id}`}><Icon name="arrow" /></Link></td>
                </tr>
              ))}
              {!filtered.length ? (
                <tr><td className="agent-empty" colSpan={7}>{history ? 'No approval history matches these filters.' : 'No approvals are waiting for review.'}</td></tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
