import { apiClient } from '../../services/api-client'

export type ApprovalStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'expired'
  | 'cancelled'
  | 'executed'
  | 'failed'

export interface ApprovalSummary {
  id: string
  display_id: string
  workflow_id: string | null
  action_type: string
  action_description: string
  requester_name: string
  risk_level: string
  status: ApprovalStatus
  version: number
  expires_at: string
  decision_by_name: string | null
  created_at: string
  decided_at: string | null
}

export interface ApprovalEvent {
  id: string
  event_type: string
  actor_user_id: string | null
  actor_name: string
  detail: Record<string, unknown>
  created_at: string
}

export interface ApprovalDetail extends ApprovalSummary {
  tool_execution_id: string | null
  sanitized_payload: Record<string, unknown>
  requester_user_id: string | null
  requires_separation: boolean
  decision_by_user_id: string | null
  decision_comment: string | null
  executed_at: string | null
  failure_code: string | null
  failure_detail: string | null
  updated_at: string
  events: ApprovalEvent[]
}

export interface ApprovalList {
  items: ApprovalSummary[]
  total: number
}

export interface ApprovalDecisionResult {
  approval: ApprovalDetail
  workflow_action: 'none' | 'resume' | 'terminate'
}

export async function listApprovals(
  scope: 'pending' | 'history' | 'all' = 'pending',
): Promise<ApprovalList> {
  const { data } = await apiClient.get<ApprovalList>('/approvals', {
    params: { scope },
  })
  return data
}

export async function getApproval(id: string): Promise<ApprovalDetail> {
  const { data } = await apiClient.get<ApprovalDetail>(`/approvals/${id}`)
  return data
}

export async function decideApproval(
  id: string,
  decision: 'approve' | 'reject',
  version: number,
  comment: string,
): Promise<ApprovalDecisionResult> {
  const { data } = await apiClient.post<ApprovalDecisionResult>(
    `/approvals/${id}/${decision}`,
    {
      expected_version: version,
      comment: comment || null,
    },
  )
  return data
}
