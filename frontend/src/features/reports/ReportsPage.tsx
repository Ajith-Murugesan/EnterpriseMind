import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { generateReport, listReports } from './report-service'

export function ReportsPage() {
  const [search, setSearch] = useState('')
  const [showGenerate, setShowGenerate] = useState(false)
  const [workflowId, setWorkflowId] = useState('')
  const [title, setTitle] = useState('')
  const [reportType, setReportType] = useState('')
  const [status, setStatus] = useState('')
  const queryClient = useQueryClient()
  const reports = useQuery({
    queryKey: ['reports', search, reportType, status],
    queryFn: () => listReports(search, reportType, status),
  })
  const generate = useMutation({
    mutationFn: () => generateReport(workflowId.trim(), title.trim()),
    onSuccess: async () => {
      setShowGenerate(false)
      setWorkflowId('')
      setTitle('')
      await queryClient.invalidateQueries({ queryKey: ['reports'] })
    },
  })

  return (
    <div className="page reports-page">
      <header className="page-header">
        <div><div className="page-kicker">Decision intelligence</div><h1>Reports</h1><p>Structured investigation outcomes, management summaries, and customer-resolution packages.</p></div>
        <button className="accent-button" type="button" onClick={() => setShowGenerate((value) => !value)}><Icon name="plus" /> Generate report</button>
      </header>
      {showGenerate ? (
        <form className="report-generate-card" onSubmit={(event) => { event.preventDefault(); generate.mutate() }}>
          <div><h2>Generate from workflow</h2><p>This reads the completed workflow state without rerunning agents or tools.</p></div>
          <label><span>Workflow ID</span><input required value={workflowId} onChange={(event) => setWorkflowId(event.target.value)} placeholder="Workflow UUID" /></label>
          <label><span>Report title</span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Optional title" /></label>
          <button className="primary-button" disabled={generate.isPending} type="submit">{generate.isPending ? 'Generating…' : 'Generate'}</button>
          {generate.isError ? <p className="form-error">The workflow is unavailable, incomplete, or you do not have access.</p> : null}
        </form>
      ) : null}
      <section className="report-metrics">
        <article className="metric-card metric-card--cyan">
          <Icon name="reports" />
          <strong>{reports.data?.total ?? 0}</strong>
          <span>Total reports</span>
        </article>
        <article className="metric-card metric-card--violet">
          <Icon name="check" />
          <strong>{reports.data?.items.filter((report) => report.status === 'completed').length ?? 0}</strong>
          <span>Completed</span>
        </article>
        <article className="metric-card metric-card--orange">
          <Icon name="clock" />
          <strong>{reports.data?.items.filter((report) => report.status !== 'completed').length ?? 0}</strong>
          <span>In progress or draft</span>
        </article>
      </section>
      <div className="report-toolbar">
        <label className="document-search"><Icon name="search" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search reports" /></label>
        <select aria-label="Report type" value={reportType} onChange={(event) => setReportType(event.target.value)}>
          <option value="">All report types</option>
          {[...new Set(reports.data?.items.map((report) => report.report_type) ?? [])].map((type) => (
            <option value={type} key={type}>{type.replaceAll('_', ' ')}</option>
          ))}
        </select>
        <select aria-label="Report status" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          <option value="completed">Completed</option>
          <option value="draft">Draft</option>
        </select>
      </div>
      <section className="report-card-grid">
        {reports.data?.items.map((report) => (
          <Link className="report-card" to={`/reports/${report.id}`} key={report.id}>
            <div className="report-card-kicker">{report.report_type.replaceAll('_', ' ')} report</div>
            <h2>{report.title}</h2>
            <p>{report.display_id} · Version {report.current_version}</p>
            <footer><span className={`document-status ${report.status}`}>{report.status}</span><strong>Updated {new Date(report.updated_at).toLocaleDateString()} <Icon name="arrow" /></strong></footer>
          </Link>
        ))}
        {!reports.data?.items.length ? <div className="report-empty"><Icon name="reports" /><h2>No reports yet</h2><p>Generate one from a completed workflow to create a reusable artifact.</p></div> : null}
      </section>
    </div>
  )
}
