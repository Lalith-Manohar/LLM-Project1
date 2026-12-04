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

export interface ListCustomersParams {
  search?: string
  country?: string
  is_active?: boolean
  sort_by?: string
  sort_dir?: 'asc' | 'desc'
  page?: number
  page_size?: number
}

export const m03Api = {
  listCustomers(params: ListCustomersParams, workspace: WorkspaceId) {
    const qs = new URLSearchParams()
    if (params.search) qs.set('search', params.search)
    if (params.country) qs.set('country', params.country)
    if (params.is_active !== undefined) qs.set('is_active', String(params.is_active))
    if (params.sort_by) qs.set('sort_by', params.sort_by)
    if (params.sort_dir) qs.set('sort_dir', params.sort_dir)
    if (params.page !== undefined) qs.set('page', String(params.page))
    if (params.page_size !== undefined) qs.set('page_size', String(params.page_size))
    const q = qs.toString()
    return apiClient.get<PaginatedCustomerResponse>(`/api/v1/customers${q ? `?${q}` : ''}`, {
      headers: wsHeaders(workspace),
    })
  },
  getCustomer(id: number, workspace: WorkspaceId) {
    return apiClient.get<Customer>(`/api/v1/customers/${id}`, {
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
