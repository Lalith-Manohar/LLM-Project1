import { apiClient } from '@/services/api/client'
import type { HealthResponse, ReadinessResponse } from '@/types/api'

export function fetchHealthStatus(): Promise<HealthResponse> {
  return apiClient.get<HealthResponse>('/health')
}

export function fetchReadinessStatus(): Promise<ReadinessResponse> {
  return apiClient.get<ReadinessResponse>('/ready')
}
