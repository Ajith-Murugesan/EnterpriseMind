import { apiClient } from '../../services/api-client'

export interface ActivityItem {
  id: string
  kind: string
  title: string
  detail: string
  status: string
  occurred_at: string
  href: string
}

export interface Overview {
  range_start: string
  range_end: string
  timezone: string
  inclusion: string
  counts: Record<string, number>
  recent_activity: ActivityItem[]
}

interface MetricValue {
  value: number | null
  unit: string
  unavailable: boolean
}

export interface LlmUsage {
  range_start: string
  range_end: string
  totals: Record<string, MetricValue>
  daily: Array<{ date: string; count: number }>
  models: Array<{
    model: string
    requests: number
    completed: number
    failed: number
    rate_limited: number
    median_latency_ms: number | null
    input_tokens: number | null
    output_tokens: number | null
    token_usage_available: boolean
  }>
}

export interface AgentAnalytics {
  statuses: Array<{ status: string; count: number }>
  median_duration_ms: number | null
  p95_duration_ms: number | null
  average_tool_calls: number | null
  average_approval_wait_ms: number | null
  failures: Array<{
    id: string
    display_id: string
    workflow_type: string
    status: string
    duration_ms: number | null
    error_code: string | null
    created_at: string
  }>
}

export interface RagAnalytics {
  total_queries: number
  unsupported_count: number
  unsupported_rate: number
  median_latency_ms: number | null
  average_relevance: number | null
  source_references: number
  outcomes: Array<{ outcome: string; count: number }>
  privacy_note: string
}

export async function getOverview(): Promise<Overview> {
  return (await apiClient.get<Overview>('/analytics/overview')).data
}

export async function getLlmUsage(days: number): Promise<LlmUsage> {
  return (await apiClient.get<LlmUsage>('/analytics/llm-usage', { params: { days } })).data
}

export async function getAgentAnalytics(days: number): Promise<AgentAnalytics> {
  return (await apiClient.get<AgentAnalytics>('/analytics/agents', { params: { days } })).data
}

export async function getRagAnalytics(days: number): Promise<RagAnalytics> {
  return (await apiClient.get<RagAnalytics>('/analytics/rag', { params: { days } })).data
}

export async function downloadAnalytics(view: string, days: number) {
  const response = await apiClient.get<Blob>('/analytics/export', {
    params: { view, days },
    responseType: 'blob',
  })
  const url = URL.createObjectURL(response.data)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${view}-analytics.csv`
  anchor.click()
  URL.revokeObjectURL(url)
}
