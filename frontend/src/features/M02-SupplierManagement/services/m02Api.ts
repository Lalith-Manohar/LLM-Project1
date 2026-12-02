import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  PaginatedSupplierResponse,
  Supplier,
  SupplierCreatePayload,
  SupplierProduct,
  SupplierProductCreatePayload,
  SupplierProductUpdatePayload,
  SupplierUpdatePayload,
} from '../types'

export function formatM02ApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    if (Array.isArray(err.detail)) {
      return err.detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(d.loc) ? d.loc.join('.') : 'Field'}: ${d.msg ?? 'Validation error'}`
        )
        .join('; ')
    }
    return err.message || 'Supplier API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected network error.'
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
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

export const m02Api = {
  listSuppliers(
    params: { search?: string; is_active?: boolean; page?: number; page_size?: number },
    workspace: WorkspaceId
  ) {
    return apiClient.get<PaginatedSupplierResponse>(
      `/api/v1/suppliers${buildQuery(params)}`,
      { headers: wsHeaders(workspace) }
    )
  },
  createSupplier(payload: SupplierCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<Supplier>('/api/v1/suppliers', payload, { headers: wsHeaders(workspace) })
  },
  updateSupplier(id: number, payload: SupplierUpdatePayload, workspace: WorkspaceId) {
    return apiClient.put<Supplier>(`/api/v1/suppliers/${id}`, payload, { headers: wsHeaders(workspace) })
  },
  setSupplierStatus(id: number, isActive: boolean, workspace: WorkspaceId) {
    return apiClient.patch<Supplier>(
      `/api/v1/suppliers/${id}/status`,
      { is_active: isActive },
      { headers: wsHeaders(workspace) }
    )
  },
  listSupplierProducts(supplierId: number, includeInactive: boolean, workspace: WorkspaceId) {
    return apiClient.get<SupplierProduct[]>(
      `/api/v1/suppliers/${supplierId}/products${buildQuery({ include_inactive: includeInactive })}`,
      { headers: wsHeaders(workspace) }
    )
  },
  createSupplierProduct(supplierId: number, payload: SupplierProductCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<SupplierProduct>(
      `/api/v1/suppliers/${supplierId}/products`,
      payload,
      { headers: wsHeaders(workspace) }
    )
  },
  updateSupplierProduct(
    supplierId: number,
    mappingId: number,
    payload: SupplierProductUpdatePayload,
    workspace: WorkspaceId
  ) {
    return apiClient.put<SupplierProduct>(
      `/api/v1/suppliers/${supplierId}/products/${mappingId}`,
      payload,
      { headers: wsHeaders(workspace) }
    )
  },
  setSupplierProductStatus(
    supplierId: number,
    mappingId: number,
    isActive: boolean,
    workspace: WorkspaceId
  ) {
    return apiClient.patch<SupplierProduct>(
      `/api/v1/suppliers/${supplierId}/products/${mappingId}/status`,
      { is_active: isActive },
      { headers: wsHeaders(workspace) }
    )
  },
}
