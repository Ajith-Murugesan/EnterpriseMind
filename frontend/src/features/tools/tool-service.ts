import { apiClient } from '../../services/api-client'

export interface ToolDefinition {
  name: string
  description: string
  version: string
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  permissions: string[]
  side_effect: 'read' | 'write'
  timeout_seconds: number
  approval_policy: 'never' | 'conditional' | 'always'
}

export interface ToolExecution {
  id: string
  workflow_id: string | null
  conversation_id: string | null
  caller_user_id: string | null
  tool_name: string
  tool_version: string
  side_effect: 'read' | 'write'
  status:
    | 'running'
    | 'completed'
    | 'failed'
    | 'blocked'
    | 'timed_out'
    | 'awaiting_approval'
  result: Record<string, unknown> | null
  error_code: string | null
  error_detail: string | null
  approval_required: boolean
  replayed: boolean
  started_at: string
  completed_at: string | null
  duration_ms: number | null
}

export interface ToolHistory {
  items: ToolExecution[]
  total: number
}

export async function listTools(): Promise<ToolDefinition[]> {
  const { data } = await apiClient.get<ToolDefinition[]>('/tools')
  return data
}

export async function listToolExecutions(): Promise<ToolHistory> {
  const { data } = await apiClient.get<ToolHistory>('/tools/executions/history')
  return data
}

export async function executeTool(
  name: string,
  argumentsPayload: Record<string, unknown>,
): Promise<ToolExecution> {
  const { data } = await apiClient.post<ToolExecution>(`/tools/${name}/execute`, {
    arguments: argumentsPayload,
    idempotency_key: crypto.randomUUID(),
  })
  return data
}

export async function resumeToolExecution(id: string): Promise<ToolExecution> {
  const { data } = await apiClient.post<ToolExecution>(`/tools/executions/${id}/resume`)
  return data
}
