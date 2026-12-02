import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type { MovementListParams, PaginatedMovementResponse } from '../types'

export function formatM10ApiError(err: unknown): {
  status: number | null
  message: string
} {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) {
      return { status: err.status, message: err.detail }
    }
    if (Array.isArray(err.detail)) {
      const joined = err.detail
        .map((item) => {
          const d = item as { loc?: unknown[]; msg?: string }
          const field = Array.isArray(d.loc) ? d.loc.join('.') : 'Field'
          return `${field}: ${d.msg ?? 'Validation error'}`
        })
        .join('; ')
      return { status: err.status, message: joined || 'Validation error.' }
    }
    return { status: err.status, message: err.message || 'M10 API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M10 API.',
  }
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== '') {
      search.set(key, String(val))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function queryFromParams(params: MovementListParams, includeProductId: boolean): string {
  return buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    ...(includeProductId ? { product_id: params.product_id } : {}),
    movement_type: params.movement_type,
    reference_type: params.reference_type,
    reference_id: params.reference_id,
    selected_workspace: params.selected_workspace,
    date_from: params.date_from,
    date_to: params.date_to,
    sort_by: params.sort_by || 'created_at',
    sort_dir: params.sort_dir || 'desc',
  })
}

export function listMovements(
  params: MovementListParams,
  workspace: WorkspaceId
): Promise<PaginatedMovementResponse> {
  const qs = queryFromParams(params, true)
  return apiClient.get<PaginatedMovementResponse>(`/api/v1/inventory/movements${qs}`, {
    headers: { 'X-NEXORA-Workspace': workspace },
  })
}

export function listProductMovements(
  productId: number,
  params: MovementListParams,
  workspace: WorkspaceId
): Promise<PaginatedMovementResponse> {
  const qs = queryFromParams(params, false)
  return apiClient.get<PaginatedMovementResponse>(
    `/api/v1/inventory/${productId}/movements${qs}`,
    {
      headers: { 'X-NEXORA-Workspace': workspace },
    }
  )
}
