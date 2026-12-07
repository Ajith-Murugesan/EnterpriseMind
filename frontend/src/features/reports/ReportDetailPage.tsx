import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { downloadReport, getReport } from './report-service'

function sectionTitle(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function sectionContent(value: unknown) {
  return typeof value === 'string' ? value : JSON.stringify(value, null, 2)
}

export function ReportDetailPage() {
  const { reportId = '' } = useParams()
  const [tab, setTab] = useState<'report' | 'evidence' | 'trace' | 'versions'>('report')
  const report = useQuery({ queryKey: ['reports', reportId], queryFn: () => getReport(reportId), enabled: Boolean(reportId) })
  const current = report.data?.versions.at(-1)

  if (report.isLoading) return <main className="session-loading">Loading report…</main>
  if (!report.data || !current) return <main className="session-loading">Report not found or unavailable.</main>

  return (
    <div className="page report-detail-page">
      <header className="page-header">
        <div><Link className="back-link" to="/reports">← Reports</Link><div className="page-kicker">Report {report.data.display_id}</div><h1>{report.data.title}</h1><p>Generated from workflow state version {current.source_state_version ?? 'unavailable'} · Version {current.version} · {new Date(report.data.created_at).toLocaleDateString()}</p></div>
        <button className="primary-button" type="button" onClick={() => void downloadReport(report.data)}><Icon name="upload" /> Export JSON</button>
      </header>
      <nav className="report-tabs" aria-label="Report views">
        {(['report', 'evidence', 'trace', 'versions'] as const).map((item) => (
          <button className={tab === item ? 'active' : ''} type="button" onClick={() => setTab(item)} key={item}>
            {item === 'trace' ? 'Agent trace' : item[0].toUpperCase() + item.slice(1)}
          </button>
        ))}
      </nav>
      <div className="report-detail-layout">
        <article className="report-document">
          {tab === 'report' ? (
            <>
              <div className="report-cover"><span>EnterpriseMind Intelligence Report</span><Icon name="reports" /><h2>{report.data.title}</h2><p>{report.data.report_type.replaceAll('_', ' ')} · {new Date(report.data.created_at).toLocaleDateString()}</p></div>
              {Object.entries(current.sections).map(([key, value]) => (
                <section key={key}>
                  <h2>{sectionTitle(key)}</h2>
                  <p>{sectionContent(value)}</p>
                </section>
              ))}
            </>
          ) : null}
          {tab === 'evidence' ? (
            <section className="report-tab-panel">
              <h2>Evidence retained with this version</h2>
              {current.evidence.map((item, index) => <pre key={index}>{JSON.stringify(item, null, 2)}</pre>)}
              {!current.evidence.length ? <p>No evidence records were retained for this report.</p> : null}
            </section>
          ) : null}
          {tab === 'trace' ? (
            <section className="report-tab-panel">
              <h2>Source workflow</h2>
              <p>This immutable report was generated from workflow state version {current.source_state_version ?? 'unavailable'} without repeating model or tool side effects.</p>
              {report.data.workflow_id ? <Link className="secondary-button" to={`/agents/${report.data.workflow_id}`}>Open agent trace <Icon name="arrow" /></Link> : null}
            </section>
          ) : null}
          {tab === 'versions' ? (
            <section className="report-tab-panel">
              <h2>Report versions</h2>
              {report.data.versions.map((version) => <div className="report-version-row" key={version.id}><span><strong>Version {version.version}</strong><small>Workflow state {version.source_state_version ?? 'unavailable'}</small></span><span>{new Date(version.created_at).toLocaleString()}</span></div>)}
            </section>
          ) : null}
        </article>
        <aside className="report-quality">
          <h2>Report quality</h2>
          {Object.entries(current.quality).map(([key, value]) => <div key={key}><span>{key.replaceAll('_', ' ')}</span><strong>{String(value)}</strong></div>)}
          <hr />
          <h2>Evidence</h2>
          <p>{current.evidence.length} structured evidence {current.evidence.length === 1 ? 'record' : 'records'} retained.</p>
          <small>Reports never rerun workflow side effects.</small>
        </aside>
      </div>
    </div>
  )
}
