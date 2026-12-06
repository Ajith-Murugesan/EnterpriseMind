import { apiClient } from '../../../services/api-client'

export interface ModelConfiguration {
  id: string
  provider: 'fake' | 'groq'
  default_model: string
  allowed_models: string[]
  temperature: number
  max_tokens: number
  timeout_seconds: number
  max_retries: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export type ModelConfigurationInput = Omit<
  ModelConfiguration,
  'id' | 'is_active' | 'created_at' | 'updated_at'
>

export interface PromptVersion {
  id: string
  name: string
  environment: string
  version: number
  template: string
  required_variables: string[]
  is_active: boolean
  created_at: string
}

export async function getModelConfiguration(): Promise<ModelConfiguration> {
  const { data } = await apiClient.get<ModelConfiguration>('/llm/config')
  return data
}

export async function updateModelConfiguration(
  input: ModelConfigurationInput,
): Promise<ModelConfiguration> {
  const { data } = await apiClient.put<ModelConfiguration>('/llm/config', input)
  return data
}

export async function getPromptVersions(): Promise<PromptVersion[]> {
  const { data } = await apiClient.get<PromptVersion[]>('/llm/prompts')
  return data
}

export async function createPromptVersion(
  name: string,
  input: {
    template: string
    required_variables: string[]
    environment: string
    activate: boolean
  },
): Promise<PromptVersion> {
  const { data } = await apiClient.post<PromptVersion>(
    `/llm/prompts/${encodeURIComponent(name)}/versions`,
    input,
  )
  return data
}

export async function activatePromptVersion(prompt: PromptVersion): Promise<PromptVersion> {
  const { data } = await apiClient.post<PromptVersion>(
    `/llm/prompts/${encodeURIComponent(prompt.name)}/versions/${prompt.version}/activate`,
    undefined,
    { params: { environment: prompt.environment } },
  )
  return data
}
