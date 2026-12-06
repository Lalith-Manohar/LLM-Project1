import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  DeadStockResponse,
  DiscontinueProductRequest,
  DiscontinueProductResponse,
  LifecycleDetailResponse,
  LifecycleEvaluationResponse,
  LifecycleListResponse,
  LifecycleSettingsResponse,
  LifecycleSourceFilter,
  LifecycleStage,
} from '../types'

export function formatLifecycleApiError(err: unknown): {
  status: number | null
  message: string
} {
  if (err instanceof ApiError) {
    const detail = err.detail
    if (typeof detail === 'string') {
      return { status: err.status, message: detail }
    }
    if (Array.isArray(detail)) {
      const joined = detail
        .map((item) => {
          const d = item as { loc?: unknown[]; msg?: string }
          const field = Array.isArray(d.loc) ? d.loc.join('.') : 'Field'
          return `${field}: ${d.msg ?? 'Validation error'}`
        })
        .join('; ')
      return { status: err.status, message: joined }
    }
    return { status: err.status, message: err.message || 'Lifecycle API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Unexpected lifecycle error.',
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

function workspaceHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export async function fetchLifecyclePortfolio(
  params: {
    source_origin: LifecycleSourceFilter
    stage?: LifecycleStage | ''
    is_dormant_stock?: boolean
    search?: string
    page?: number
    page_size?: number
  },
  workspace: WorkspaceId
): Promise<LifecycleListResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    page: params.page || 1,
    page_size: params.page_size || 15,
    stage: params.stage || undefined,
    is_dormant_stock: params.is_dormant_stock,
    search: params.search?.trim() || undefined,
  })
  return apiClient.get<LifecycleListResponse>(`/api/v1/intelligence/lifecycle${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchLifecycleSkuDetail(
  productIdOrSku: number | string,
  workspace: WorkspaceId,
  lookupBy: 'auto' | 'stock_code' | 'id' = 'auto'
): Promise<LifecycleDetailResponse> {
  const qs = lookupBy && lookupBy !== 'auto' ? `?by=${encodeURIComponent(lookupBy)}` : ''
  return apiClient.get<LifecycleDetailResponse>(
    `/api/v1/intelligence/lifecycle/${encodeURIComponent(String(productIdOrSku))}${qs}`,
    {
      headers: workspaceHeaders(workspace),
    }
  )
}

export async function evaluateLifecycleBatch(
  payload: { source_origin: LifecycleSourceFilter; stock_codes?: string[] },
  workspace: WorkspaceId
): Promise<LifecycleEvaluationResponse> {
  return apiClient.post<LifecycleEvaluationResponse>(
    '/api/v1/intelligence/lifecycle/evaluate',
    payload,
    {
      headers: workspaceHeaders(workspace),
    }
  )
}

export async function fetchDeadStock(
  params: { source_origin: LifecycleSourceFilter; page?: number; page_size?: number },
  workspace: WorkspaceId
): Promise<DeadStockResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    page: params.page || 1,
    page_size: params.page_size || 15,
  })
  return apiClient.get<DeadStockResponse>(`/api/v1/intelligence/dead-stock${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function discontinueProduct(
  productId: number,
  payload: DiscontinueProductRequest,
  workspace: WorkspaceId
): Promise<DiscontinueProductResponse> {
  return apiClient.patch<DiscontinueProductResponse>(
    `/api/v1/intelligence/lifecycle/${productId}/discontinue`,
    payload,
    {
      headers: workspaceHeaders(workspace),
    }
  )
}

export async function fetchLifecycleSettings(
  workspace: WorkspaceId
): Promise<LifecycleSettingsResponse> {
  return apiClient.get<LifecycleSettingsResponse>('/api/v1/settings/lifecycle', {
    headers: workspaceHeaders(workspace),
  })
}

export async function updateLifecycleSettings(
  payload: Record<string, string | number | undefined>,
  workspace: WorkspaceId
): Promise<LifecycleSettingsResponse> {
  return apiClient.put<LifecycleSettingsResponse>('/api/v1/settings/lifecycle', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function resetLifecycleSettings(
  operatorRef: string | undefined,
  workspace: WorkspaceId
): Promise<LifecycleSettingsResponse> {
  return apiClient.post<LifecycleSettingsResponse>(
    '/api/v1/settings/lifecycle/reset',
    operatorRef ? { operator_ref: operatorRef } : {},
    {
      headers: workspaceHeaders(workspace),
    }
  )
}
