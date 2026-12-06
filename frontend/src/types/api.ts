export interface ComponentHealth {
  status: 'ok' | 'degraded' | 'unavailable'
  detail: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  service: string
  version: string
  request_id: string
  components: Record<string, ComponentHealth>
}

