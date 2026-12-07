import { apiClient } from '../../services/api-client'

export interface DependencyStatus {
  status: 'ok' | 'degraded'
  detail: string | null
}

export interface OperationalMetric {
  name: string
  value: number
  unit: string
  status: 'healthy' | 'warning' | 'critical'
}

export interface OperationalAlert {
  code: string
  severity: 'warning' | 'critical'
  title: string
  detail: string
  runbook: string
}

export interface ObservabilityOverview {
  generated_at: string
  status: 'ok' | 'degraded'
  dependencies: Record<string, DependencyStatus>
  metrics: OperationalMetric[]
  alerts: OperationalAlert[]
  trace_export_enabled: boolean
}

export interface TraceSummary {
  trace_id: string
  started_at: string
  completed_at: string | null
  status: string
  model_calls: number
  tool_calls: number
  workflow_runs: number
  errors: number
  duration_ms: number | null
}

export interface EvaluationReport {
  dataset_version: string
  generated_at: string
  passed: boolean
  metrics: Array<{
    name: string
    value: number
    threshold: number
    passed: boolean
  }>
  cases: Array<{
    case_id: string
    suite: 'agent' | 'llm'
    passed: boolean
    detail: string
  }>
}

export async function getObservabilityOverview() {
  return (await apiClient.get<ObservabilityOverview>('/observability/overview')).data
}

export async function listObservabilityTraces() {
  return (await apiClient.get<TraceSummary[]>('/observability/traces')).data
}

export async function getEvaluationReport() {
  return (await apiClient.get<EvaluationReport>('/observability/evaluation')).data
}
