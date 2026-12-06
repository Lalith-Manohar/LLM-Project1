import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  EvaluateSkuResponse,
  InventoryRecommendRequest,
  InventoryRecommendResponse,
  PlannerRecommendationsResponse,
  PlannerRefreshRequest,
  PlannerRefreshResponse,
  RiskStatus,
} from '../types'

function workspaceHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function formatPlannerApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409) {
      return typeof err.detail === 'string' && err.detail
        ? `Refresh already in progress: ${err.detail}`
        : 'A portfolio refresh is already running. Please wait and try again.'
    }
    if (typeof err.detail === 'string' && err.detail) return err.detail
    return err.message || 'Predictive Planner API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected Predictive Planner error.'
}

export async function fetchPlannerRecommendations(
  params: {
    horizon_days: number
    risk_status?: RiskStatus | ''
    search?: string
    page?: number
    page_size?: number
  },
  workspace: WorkspaceId
): Promise<PlannerRecommendationsResponse> {
  const qs = new URLSearchParams()
  qs.set('horizon_days', String(params.horizon_days))
  if (params.risk_status) qs.set('risk_status', params.risk_status)
  if (params.search?.trim()) qs.set('search', params.search.trim())
  qs.set('page', String(params.page ?? 1))
  qs.set('page_size', String(params.page_size ?? 25))

  return apiClient.get<PlannerRecommendationsResponse>(
    `/api/v1/planner/recommendations?${qs.toString()}`,
    { headers: workspaceHeaders(workspace) }
  )
}

export async function evaluatePlannerSku(
  payload: {
    product_id?: number
    stock_code?: string
    horizon_days: number
    safety_factor_override?: number
    persist_forecast?: boolean
  },
  workspace: WorkspaceId
): Promise<EvaluateSkuResponse> {
  return apiClient.post<EvaluateSkuResponse>('/api/v1/planner/evaluate-sku', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function requestInventoryRecommendation(
  payload: InventoryRecommendRequest,
  workspace: WorkspaceId
): Promise<InventoryRecommendResponse> {
  return apiClient.post<InventoryRecommendResponse>('/api/v1/inventory/recommend', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function refreshPlannerPortfolio(
  payload: PlannerRefreshRequest,
  workspace: WorkspaceId
): Promise<PlannerRefreshResponse> {
  return apiClient.post<PlannerRefreshResponse>('/api/v1/planner/refresh', payload, {
    headers: workspaceHeaders(workspace),
  })
}
