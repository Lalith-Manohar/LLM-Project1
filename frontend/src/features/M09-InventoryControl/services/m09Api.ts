import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  CategoryOption,
  InventoryAdjustmentPayload,
  InventoryAdjustmentResponse,
  InventoryListParams,
  InventorySettingsPayload,
  InventoryStockItem,
  PaginatedInventoryResponse,
} from '../types'

export function formatM09ApiError(err: unknown): {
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
    return { status: err.status, message: err.message || 'M09 API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M09 API.',
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== '') {
      search.set(key, String(val))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function provenanceHeaders(workspace: WorkspaceId, includeCorrelation = false): Record<string, string> {
  const headers: Record<string, string> = { 'X-NEXORA-Workspace': workspace }
  if (includeCorrelation) {
    const corrId =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? `m09-${crypto.randomUUID()}`
        : `m09-${Date.now()}`
    headers['X-Correlation-ID'] = corrId
  }
  return headers
}

export function listInventory(
  params: InventoryListParams,
  workspace: WorkspaceId
): Promise<PaginatedInventoryResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    search: params.search?.trim() || undefined,
    category_id: params.category_id,
    is_active: params.is_active,
    stock_status: params.stock_status,
    low_stock_only: params.low_stock_only ? true : undefined,
    sort_by: params.sort_by || 'stock_code',
    sort_dir: params.sort_dir || 'asc',
  })
  return apiClient.get<PaginatedInventoryResponse>(`/api/v1/inventory${qs}`, {
    headers: provenanceHeaders(workspace),
  })
}

export function getInventoryItem(
  productId: number,
  workspace: WorkspaceId
): Promise<InventoryStockItem> {
  return apiClient.get<InventoryStockItem>(`/api/v1/inventory/${productId}`, {
    headers: provenanceHeaders(workspace),
  })
}

export function createInventoryAdjustment(
  payload: InventoryAdjustmentPayload,
  workspace: WorkspaceId
): Promise<InventoryAdjustmentResponse> {
  return apiClient.post<InventoryAdjustmentResponse>('/api/v1/inventory/adjustments', payload, {
    headers: provenanceHeaders(workspace, true),
  })
}

export function updateInventorySettings(
  productId: number,
  payload: InventorySettingsPayload,
  workspace: WorkspaceId
): Promise<InventoryStockItem> {
  return apiClient.put<InventoryStockItem>(`/api/v1/inventory/${productId}/settings`, payload, {
    headers: provenanceHeaders(workspace, true),
  })
}

export async function listInventoryCategories(workspace: WorkspaceId): Promise<CategoryOption[]> {
  const res = await apiClient.get<{ items: CategoryOption[] }>(
    '/api/v1/categories?page=1&page_size=100',
    { headers: provenanceHeaders(workspace) }
  )
  return res.items ?? []
}
