import { apiClient } from './api-client'
import type { HealthResponse } from '../types/api'

export async function getLiveness(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>('/health/live')
  return response.data
}

