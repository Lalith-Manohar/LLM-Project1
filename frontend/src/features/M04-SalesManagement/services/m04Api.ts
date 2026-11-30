import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type { PaginatedSaleResponse, Sale, SaleCreatePayload, SalesSummary } from '../types'

export function formatM04ApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    if (Array.isArray(err.detail)) {
      return err.detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(d.loc) ? d.loc.join('.') : 'Field'}: ${d.msg ?? 'Validation error'}`
        )
        .join('; ')
    }
    return err.message || 'Sales API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected network error.'
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  }
  const str = qs.toString()
  return str ? `?${str}` : ''
}

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export const m04Api = {
  listSales(
    params: { source_origin?: string; transaction_type?: string; search?: string; page?: number; page_size?: number },
    workspace: WorkspaceId
  ) {
    return apiClient.get<PaginatedSaleResponse>(`/api/v1/sales${buildQuery(params)}`, {
      headers: wsHeaders(workspace),
    })
  },
  getSummary(sourceOrigin: 'operational' | 'uci_historical', workspace: WorkspaceId) {
    return apiClient.get<SalesSummary>(
      `/api/v1/sales/summary${buildQuery({ source_origin: sourceOrigin })}`,
      { headers: wsHeaders(workspace) }
    )
  },
  createSale(payload: SaleCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<Sale>('/api/v1/sales', payload, { headers: wsHeaders(workspace) })
  },
  reverseSale(saleId: number, reason: string, workspace: WorkspaceId) {
    return apiClient.post<Sale>(
      `/api/v1/sales/${saleId}/reverse`,
      { reason },
      { headers: wsHeaders(workspace) }
    )
  },
}
