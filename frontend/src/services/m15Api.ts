import { apiRequest } from '@/services/api/client'
import type {
  AnomalyConfig,
  AnomalyConfigUpdate,
  AnomalyFilterParams,
  AnomalyScanRequest,
  AnomalyScanResponse,
  PaginatedAnomalyResponse,
} from '@/types/m15'

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      qs.set(key, String(value))
    }
  }
  const encoded = qs.toString()
  return encoded ? `?${encoded}` : ''
}

function workspaceHeaders(workspace?: string | null): Record<string, string> {
  return workspace ? { 'X-NEXORA-Workspace': workspace } : {}
}

export const m15Api = {
  listAnomalies(
    params: AnomalyFilterParams = {},
    signal?: AbortSignal,
  ): Promise<PaginatedAnomalyResponse> {
    const query = buildQuery({
      anomaly_type: params.anomaly_type,
      detection_method: params.detection_method,
      severity: params.severity,
      product_id: params.product_id,
      start_date: params.start_date,
      end_date: params.end_date,
      limit: params.limit,
      offset: params.offset,
    })
    return apiRequest<PaginatedAnomalyResponse>(
      `/api/v1/intelligence/anomalies${query}`,
      { signal },
    )
  },

  runScan(
    payload: AnomalyScanRequest = {},
    workspace?: string | null,
  ): Promise<AnomalyScanResponse> {
    return apiRequest<AnomalyScanResponse>('/api/v1/intelligence/anomalies/scan', {
      method: 'POST',
      headers: workspaceHeaders(workspace),
      body: payload,
    })
  },

  getConfig(signal?: AbortSignal): Promise<AnomalyConfig> {
    return apiRequest<AnomalyConfig>('/api/v1/settings/anomalies', { signal })
  },

  updateConfig(
    payload: AnomalyConfigUpdate,
    workspace?: string | null,
  ): Promise<AnomalyConfig> {
    return apiRequest<AnomalyConfig>('/api/v1/settings/anomalies', {
      method: 'PUT',
      headers: workspaceHeaders(workspace),
      body: payload,
    })
  },

  resetConfig(workspace?: string | null): Promise<AnomalyConfig> {
    return apiRequest<AnomalyConfig>('/api/v1/settings/anomalies/reset', {
      method: 'POST',
      headers: workspaceHeaders(workspace),
    })
  },
}
