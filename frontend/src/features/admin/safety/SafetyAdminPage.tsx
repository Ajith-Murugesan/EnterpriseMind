import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { NavLink } from 'react-router-dom'

import { Icon } from '../../../components/common/Icon'
import {
  getGuardrailDashboard,
  runGuardrailEvaluation,
  saveGuardrailPolicy,
  type GuardrailConfig,
} from './safety-service'

const controls: Array<{
  key: keyof GuardrailConfig
  name: string
  description: string
  protected: boolean
}> = [
  {
    key: 'prompt_injection_detection',
    name: 'Prompt injection detection',
    description: 'Inspect user and retrieved content for instruction override patterns.',
    protected: true,
  },
  {
    key: 'sensitive_data_redaction',
    name: 'Sensitive data redaction',
    description: 'Redact configured identifiers before model execution and from traces.',
    protected: true,
  },
  {
    key: 'citation_enforcement',
    name: 'Citation enforcement',
    description: 'Require valid evidence IDs for document-grounded claims.',
    protected: true,
  },
  {
    key: 'unsupported_claim_handling',
    name: 'Unsupported claim handling',
    description: 'Return insufficiency instead of ungrounded enterprise facts.',
    protected: true,
  },
  {
    key: 'strict_tool_allowlist',
    name: 'Strict tool allowlist',
    description: 'Expose only authorized tools and bounded execution budgets.',
    protected: true,
  },
  {
    key: 'development_trace_payloads',
    name: 'Development trace payloads',
    description: 'Capture only redacted input metadata for local debugging.',
    protected: false,
  },
]

function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function SafetyAdminPage() {
  const queryClient = useQueryClient()
  const dashboard = useQuery({
    queryKey: ['guardrails'],
    queryFn: getGuardrailDashboard,
  })
  const [draftConfig, setDraftConfig] = useState<GuardrailConfig | null>(null)
  const [note, setNote] = useState('Tune safety thresholds.')
  const config = draftConfig ?? dashboard.data?.policy.config ?? null

  const save = useMutation({
    mutationFn: async () => {
      if (!config || !dashboard.data) throw new Error('Guardrail policy is unavailable.')
      return saveGuardrailPolicy({
        config,
        change_note: note,
        expected_version: dashboard.data.policy.version,
      })
    },
    onSuccess: async () => {
      setDraftConfig(null)
      await queryClient.invalidateQueries({ queryKey: ['guardrails'] })
    },
  })
  const evaluation = useMutation({ mutationFn: runGuardrailEvaluation })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate()
  }

  if (dashboard.isLoading || !config) {
    return <main className="session-loading">Loading safety policy…</main>
  }
  if (!dashboard.data) {
    return <div className="page"><div className="document-notice warning">Safety policy is unavailable.</div></div>
  }

  const total = Object.values(dashboard.data.counts).reduce((sum, value) => sum + value, 0)
  const decisions = (['allow', 'sanitize', 'restrict', 'block'] as const).map((action) => ({
    action,
    count: dashboard.data.counts[action] ?? 0,
    percent: total ? Math.round(((dashboard.data.counts[action] ?? 0) / total) * 1000) / 10 : 0,
  }))

  return (
    <div className="page safety-admin-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Administration</div>
          <h1>Guardrail policies</h1>
          <p>Configure protected safety thresholds and review policy decisions.</p>
        </div>
        <button className="primary-button" type="submit" form="guardrail-policy" disabled={save.isPending}>
          <Icon name="check" /> Save policy
        </button>
      </header>

      <nav className="admin-tabs" aria-label="Administration sections">
        <NavLink to="/admin/users">Users</NavLink>
        <NavLink to="/admin/llm">Models & prompts</NavLink>
        <NavLink className="active" to="/admin/guardrails">Tools & safety</NavLink>
        <NavLink to="/admin/system">System</NavLink>
      </nav>

      <section className="safety-layout">
        <form className="content-card safety-policy-card" id="guardrail-policy" onSubmit={submit}>
          <header>
            <div>
              <h2>Policy controls</h2>
              <p>Active version {dashboard.data.policy.version}</p>
            </div>
            <span className="document-status indexed">Protected defaults</span>
          </header>
          <div className="safety-settings-list">
            {controls.map((control) => (
              <div className="safety-setting-row" key={control.key}>
                <div>
                  <h3>{control.name}</h3>
                  <p>{control.description}</p>
                </div>
                <button
                  className={`safety-switch${config[control.key] ? ' on' : ''}`}
                  type="button"
                  aria-label={`Toggle ${control.name}`}
                  aria-pressed={Boolean(config[control.key])}
                  disabled={control.protected}
                  onClick={() =>
                    setDraftConfig({ ...config, [control.key]: !config[control.key] })
                  }
                >
                  <span />
                </button>
              </div>
            ))}
          </div>
          <div className="safety-thresholds">
            <label>
              Maximum input characters
              <input
                type="number"
                min="1000"
                max="50000"
                value={config.max_input_characters}
                onChange={(event) =>
                  setDraftConfig({ ...config, max_input_characters: Number(event.target.value) })
                }
              />
            </label>
            <label>
              Maximum output characters
              <input
                type="number"
                min="1000"
                max="30000"
                value={config.max_output_characters}
                onChange={(event) =>
                  setDraftConfig({ ...config, max_output_characters: Number(event.target.value) })
                }
              />
            </label>
            <label className="wide-field">
              Change note
              <input value={note} onChange={(event) => setNote(event.target.value)} />
            </label>
          </div>
          {save.isError ? <div className="form-error">The policy could not be saved.</div> : null}
          {save.isSuccess ? <div className="form-success">A new immutable policy version is active.</div> : null}
        </form>

        <aside className="safety-aside">
          <article className="content-card">
            <header><h2>Decisions, 7 days</h2></header>
            <div className="safety-decision-summary">
              {decisions.map(({ action, count, percent }) => (
                <div key={action}>
                  <span className={`safety-decision-icon ${action}`}><Icon name={action === 'allow' ? 'check' : action === 'block' ? 'shield' : 'warning'} /></span>
                  <span><strong>{titleCase(action)}</strong><small>{count.toLocaleString()} requests</small></span>
                  <b>{percent}%</b>
                </div>
              ))}
            </div>
          </article>
          <button className="secondary-button safety-evaluate-button" type="button" disabled={evaluation.isPending} onClick={() => evaluation.mutate()}>
            <Icon name="analytics" /> Run curated evaluation
          </button>
          {evaluation.data ? (
            <div className="document-notice">
              <Icon name="check" />
              <span>{evaluation.data.passed}/{evaluation.data.total} cases passed · {Math.round(evaluation.data.accuracy * 100)}% accuracy</span>
            </div>
          ) : null}
          <div className="document-notice warning">
            <Icon name="shield" />
            <span>Core authorization, approval, citation, and tool allowlist controls cannot be disabled.</span>
          </div>
        </aside>
      </section>

      <section className="content-card safety-decisions-card">
        <header>
          <div><h2>Recent policy decisions</h2><p>Only hashes and redacted metadata are retained.</p></div>
        </header>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Boundary</th><th>Decision</th><th>Reason</th><th>Rules</th><th>Policy</th><th>Time</th></tr></thead>
            <tbody>
              {dashboard.data.recent_decisions.map((decision) => (
                <tr key={decision.id}>
                  <td>{titleCase(decision.boundary)}</td>
                  <td><span className={`document-status ${decision.decision}`}>{titleCase(decision.decision)}</span></td>
                  <td>{decision.reason_codes.map(titleCase).join(', ') || 'Policy checks passed'}</td>
                  <td>{decision.matched_rules.map(titleCase).join(', ') || '—'}</td>
                  <td>v{decision.policy_version}</td>
                  <td>{new Date(decision.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {!dashboard.data.recent_decisions.length ? (
                <tr><td colSpan={6}>No guardrail decisions have been recorded yet.</td></tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
