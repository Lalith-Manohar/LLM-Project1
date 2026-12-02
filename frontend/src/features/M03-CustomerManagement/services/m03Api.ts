import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  Customer,
  CustomerCreatePayload,
  CustomerUpdatePayload,
  PaginatedCustomerResponse,
} from '../types'

export function formatM03ApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    if (Array.isArray(err.detail)) {
      return err.detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(d.loc) ? d.loc.join('.') : 'Field'}: ${d.msg ?? 'Validation error'}`
        )
        .join('; ')
    }
    return err.message || 'Customer API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected network error.'
}

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export const m03Api = {
  listCustomers(params: { search?: string; is_active?: boolean }, workspace: WorkspaceId) {
    const qs = new URLSearchParams()
    if (params.search) qs.set('search', params.search)
    if (params.is_active !== undefined) qs.set('is_active', String(params.is_active))
    const q = qs.toString()
    return apiClient.get<PaginatedCustomerResponse>(`/api/v1/customers${q ? `?${q}` : ''}`, {
      headers: wsHeaders(workspace),
    })
  },
  createCustomer(payload: CustomerCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<Customer>('/api/v1/customers', payload, { headers: wsHeaders(workspace) })
  },
  updateCustomer(id: number, payload: CustomerUpdatePayload, workspace: WorkspaceId) {
    return apiClient.put<Customer>(`/api/v1/customers/${id}`, payload, { headers: wsHeaders(workspace) })
  },
  setCustomerStatus(id: number, isActive: boolean, workspace: WorkspaceId) {
    return apiClient.patch<Customer>(
      `/api/v1/customers/${id}/status`,
      { is_active: isActive },
      { headers: wsHeaders(workspace) }
    )
  },
}
