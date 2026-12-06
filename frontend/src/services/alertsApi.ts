import { apiRequest } from '@/services/api/client'
import type { AlertFilterParams, AlertItem, PaginatedAlertResponse } from '@/types/sys03'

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

export const alertsApi = {
  listAlerts(
    params: AlertFilterParams = {},
    workspace?: string | null,
    signal?: AbortSignal,
  ): Promise<PaginatedAlertResponse> {
    const query = buildQuery({
      alert_status: params.alert_status,
      severity: params.severity,
      source_module: params.source_module,
      product_id: params.product_id,
      limit: params.limit,
      offset: params.offset,
    })
    return apiRequest<PaginatedAlertResponse>(`/api/v1/alerts${query}`, {
      headers: workspaceHeaders(workspace),
      signal,
    })
  },

  acknowledgeAlert(alertId: number, workspace?: string | null): Promise<AlertItem> {
    return apiRequest<AlertItem>(`/api/v1/alerts/${alertId}/acknowledge`, {
      method: 'PATCH',
      headers: workspaceHeaders(workspace),
    })
  },

  resolveAlert(alertId: number, workspace?: string | null): Promise<AlertItem> {
    return apiRequest<AlertItem>(`/api/v1/alerts/${alertId}/resolve`, {
      method: 'PATCH',
      headers: workspaceHeaders(workspace),
    })
  },
}
