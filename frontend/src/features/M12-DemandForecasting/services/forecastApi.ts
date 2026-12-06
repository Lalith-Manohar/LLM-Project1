import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  B2BAggregateRequest,
  B2BAggregateResponse,
  CatalogSkuListResponse,
  ForecastApiResponse,
  ForecastHistoryResponse,
  ForecastRequestPayload,
  ModelInfoResponse,
  ModelMetricsResponse,
  OperationalPredictPayload,
  PaginatedQuarantineResponse,
  RetrainRunRequest,
  RetrainRunResponse,
  SkuForecastLookupResponse,
  SupportedHorizonsResponse,
} from '../types'

function workspaceHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function formatForecastApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    return err.message || 'Forecast API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected forecasting error.'
}

export async function fetchSupportedHorizons(
  workspace: WorkspaceId
): Promise<SupportedHorizonsResponse> {
  return apiClient.get<SupportedHorizonsResponse>('/api/v1/forecast/horizons', {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchModelMetrics(
  workspace: WorkspaceId
): Promise<ModelMetricsResponse> {
  return apiClient.get<ModelMetricsResponse>('/api/v1/forecast/model-metrics', {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchModelInfo(
  workspace: WorkspaceId
): Promise<ModelInfoResponse> {
  return apiClient.get<ModelInfoResponse>('/api/v1/forecast/model-info', {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchCatalogSkus(
  search: string,
  workspace: WorkspaceId,
  limit = 25
): Promise<CatalogSkuListResponse> {
  const qs = new URLSearchParams()
  if (search.trim()) qs.set('search', search.trim())
  qs.set('limit', String(limit))
  return apiClient.get<CatalogSkuListResponse>(`/api/v1/forecast/catalog-skus?${qs.toString()}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchSkuForecast(
  skuId: string,
  horizons: number[],
  persist: boolean,
  workspace: WorkspaceId
): Promise<SkuForecastLookupResponse> {
  const qs = new URLSearchParams()
  for (const h of horizons) {
    qs.append('horizons', String(h))
  }
  if (persist) qs.set('persist', 'true')
  return apiClient.get<SkuForecastLookupResponse>(
    `/api/v1/forecast/sku/${encodeURIComponent(skuId.trim())}?${qs.toString()}`,
    { headers: workspaceHeaders(workspace) }
  )
}

export async function postForecast(
  payload: ForecastRequestPayload,
  workspace: WorkspaceId
): Promise<ForecastApiResponse> {
  return apiClient.post<ForecastApiResponse>('/api/v1/forecast/', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function postForecastPredict(
  payload: ForecastRequestPayload,
  workspace: WorkspaceId
): Promise<ForecastApiResponse> {
  return apiClient.post<ForecastApiResponse>('/api/v1/forecast/predict', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function postOperationalPredict(
  payload: OperationalPredictPayload,
  workspace: WorkspaceId
): Promise<SkuForecastLookupResponse> {
  return apiClient.post<SkuForecastLookupResponse>('/api/v1/forecast/operational/predict', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function postB2BAggregate(
  payload: B2BAggregateRequest,
  workspace: WorkspaceId
): Promise<B2BAggregateResponse> {
  return apiClient.post<B2BAggregateResponse>('/api/v1/forecast/b2b-aggregate', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchForecastHistory(
  productId: number,
  limit: number,
  offset: number,
  workspace: WorkspaceId
): Promise<ForecastHistoryResponse> {
  const qs = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  return apiClient.get<ForecastHistoryResponse>(
    `/api/v1/forecast/history/${productId}?${qs.toString()}`,
    { headers: workspaceHeaders(workspace) }
  )
}

export async function fetchDemandQuarantine(
  params: { quarantine_status?: string; limit?: number; offset?: number },
  workspace: WorkspaceId
): Promise<PaginatedQuarantineResponse> {
  const qs = new URLSearchParams()
  if (params.quarantine_status) qs.set('quarantine_status', params.quarantine_status)
  qs.set('limit', String(params.limit ?? 20))
  qs.set('offset', String(params.offset ?? 0))
  return apiClient.get<PaginatedQuarantineResponse>(
    `/api/v1/intelligence/demand-quarantine?${qs.toString()}`,
    { headers: workspaceHeaders(workspace) }
  )
}

export async function postDriftCheck(
  payload: RetrainRunRequest,
  workspace: WorkspaceId
): Promise<RetrainRunResponse> {
  return apiClient.post<RetrainRunResponse>('/api/v1/forecast/retrain', payload, {
    headers: workspaceHeaders(workspace),
  })
}
