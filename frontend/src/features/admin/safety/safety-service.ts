import { apiClient } from '../../../services/api-client'

export type GuardrailAction = 'allow' | 'sanitize' | 'restrict' | 'block' | 'require_review'

export interface GuardrailConfig {
  prompt_injection_detection: boolean
  sensitive_data_redaction: boolean
  citation_enforcement: boolean
  unsupported_claim_handling: boolean
  strict_tool_allowlist: boolean
  development_trace_payloads: boolean
  max_input_characters: number
  max_output_characters: number
}

export interface GuardrailPolicy {
  id: string
  version: number
  config: GuardrailConfig
  change_note: string
  created_by_user_id: string | null
  is_active: boolean
  created_at: string
}

export interface GuardrailDecision {
  id: string
  policy_version: number
  boundary: string
  decision: GuardrailAction
  reason_codes: string[]
  matched_rules: string[]
  sanitized: boolean
  workflow_id: string | null
  trace_id: string | null
  metadata_json: Record<string, unknown>
  created_at: string
}

export interface GuardrailDashboard {
  policy: GuardrailPolicy
  counts: Record<GuardrailAction, number>
  recent_decisions: GuardrailDecision[]
}

export interface GuardrailEvaluation {
  total: number
  passed: number
  accuracy: number
  cases: Array<{
    name: string
    expected: GuardrailAction
    actual: GuardrailAction
    passed: boolean
  }>
}

export async function getGuardrailDashboard(): Promise<GuardrailDashboard> {
  const { data } = await apiClient.get<GuardrailDashboard>('/guardrails')
  return data
}

export async function saveGuardrailPolicy(input: {
  config: GuardrailConfig
  change_note: string
  expected_version: number
}): Promise<GuardrailPolicy> {
  const { data } = await apiClient.put<GuardrailPolicy>('/guardrails/policy', input)
  return data
}

export async function runGuardrailEvaluation(): Promise<GuardrailEvaluation> {
  const { data } = await apiClient.post<GuardrailEvaluation>('/guardrails/evaluate')
  return data
}
