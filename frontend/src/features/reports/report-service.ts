import { apiClient } from '../../services/api-client'

export interface ReportSummary {
  id: string
  display_id: string
  workflow_id: string | null
  report_type: string
  title: string
  status: string
  current_version: number
  created_at: string
  updated_at: string
}

export interface ReportVersion {
  id: string
  version: number
  source_state_version: number | null
  sections: Record<string, unknown>
  evidence: Array<Record<string, unknown>>
  quality: Record<string, unknown>
  created_at: string
}

export interface ReportDetail extends ReportSummary {
  versions: ReportVersion[]
}

export async function listReports(search = '', reportType = '', status = '') {
  return (await apiClient.get<{ items: ReportSummary[]; total: number }>('/reports', {
    params: {
      search: search || undefined,
      report_type: reportType || undefined,
      status: status || undefined,
    },
  })).data
}

export async function getReport(id: string) {
  return (await apiClient.get<ReportDetail>(`/reports/${id}`)).data
}

export async function generateReport(workflowId: string, title?: string) {
  return (await apiClient.post<ReportDetail>('/reports', {
    workflow_id: workflowId,
    title: title || null,
    report_type: 'workflow',
  })).data
}

export async function downloadReport(report: ReportSummary) {
  const response = await apiClient.get<Blob>(`/reports/${report.id}/export`, { responseType: 'blob' })
  const url = URL.createObjectURL(response.data)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${report.display_id.toLowerCase()}-v${report.current_version}.json`
  anchor.click()
  URL.revokeObjectURL(url)
}
