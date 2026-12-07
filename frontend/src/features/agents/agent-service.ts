import { apiClient } from '../../services/api-client'

export type AgentStatus =
  | 'starting'
  | 'running'
  | 'waiting_approval'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'timed_out'

export interface AgentExecutionSummary {
  id: string
  display_id: string
  workflow_type: string
  request: string
  intent: string | null
  route: string[]
  status: AgentStatus
  current_node: string | null
  created_at: string
  completed_at: string | null
  duration_ms: number | null
}

export interface AgentCheckpoint {
  id: string
  sequence: number
  node: string
  status: string
  output: Record<string, unknown> | null
  error_code: string | null
  error_detail: string | null
  created_at: string
}

export interface AgentExecution extends AgentExecutionSummary {
  requester_user_id: string | null
  conversation_id: string | null
  priority: string
  route_reason: string | null
  state_version: number
  state: {
    schema_version: number
    request: string
    evidence: Array<Record<string, unknown>>
    tool_results: Array<Record<string, unknown>>
    outputs: Record<string, unknown>
    errors: Array<Record<string, string>>
    final_response: string | null
    model_calls: number
    tool_calls: number
  }
  final_output: Record<string, unknown> | null
  error_code: string | null
  error_detail: string | null
  cancel_requested: boolean
  started_at: string | null
  updated_at: string
  checkpoints: AgentCheckpoint[]
}

export interface AgentExecutionList {
  items: AgentExecutionSummary[]
  total: number
}

export interface StartAgentExecution {
  request: string
  workflow_type: 'auto' | 'complaint_investigation' | 'order_lookup' | 'support_ticket'
  priority: 'normal' | 'high'
}

export async function listAgentExecutions(): Promise<AgentExecutionList> {
  const { data } = await apiClient.get<AgentExecutionList>('/agents/executions')
  return data
}

export async function getAgentExecution(id: string): Promise<AgentExecution> {
  const { data } = await apiClient.get<AgentExecution>(`/agents/executions/${id}`)
  return data
}

export async function startAgentExecution(
  payload: StartAgentExecution,
): Promise<AgentExecution> {
  const { data } = await apiClient.post<AgentExecution>('/agents/executions', payload)
  return data
}

export async function cancelAgentExecution(id: string): Promise<AgentExecution> {
  const { data } = await apiClient.post<AgentExecution>(
    `/agents/executions/${id}/cancel`,
  )
  return data
}

export async function resumeAgentExecution(id: string): Promise<AgentExecution> {
  const { data } = await apiClient.post<AgentExecution>(
    `/agents/executions/${id}/resume`,
  )
  return data
}
