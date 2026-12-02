import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  AnalyticsComparisonsResponse,
  AnalyticsCountriesResponse,
  AnalyticsFilterParams,
  AnalyticsSkuRankingsResponse,
  AnalyticsSummaryResponse,
  AnalyticsTimeSeriesResponse,
} from '../types'

/** Extracts structured FastAPI / Pydantic v2 error messages cleanly without swallowing status codes. */
export function formatAnalyticsApiError(err: unknown): {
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
    return { status: err.status, message: err.message || 'Analytics API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Unexpected analytics error.',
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

function workspaceHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export async function fetchAnalyticsSummary(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId
): Promise<AnalyticsSummaryResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    start_date: params.start_date,
    end_date: params.end_date,
    country: params.country,
    category_id: params.category_id,
    stock_code: params.stock_code,
  })
  return apiClient.get<AnalyticsSummaryResponse>(`/api/v1/analytics/summary${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchAnalyticsTimeSeries(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId
): Promise<AnalyticsTimeSeriesResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    granularity: params.granularity || 'month',
    start_date: params.start_date,
    end_date: params.end_date,
    country: params.country,
    category_id: params.category_id,
    stock_code: params.stock_code,
  })
  return apiClient.get<AnalyticsTimeSeriesResponse>(`/api/v1/analytics/timeseries${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchAnalyticsCountries(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId
): Promise<AnalyticsCountriesResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    start_date: params.start_date,
    end_date: params.end_date,
    category_id: params.category_id,
    stock_code: params.stock_code,
    limit: params.limit || 10,
  })
  return apiClient.get<AnalyticsCountriesResponse>(`/api/v1/analytics/countries${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchAnalyticsSkuRankings(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId
): Promise<AnalyticsSkuRankingsResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    order: params.order || 'top',
    sort_by: params.sort_by || 'revenue',
    start_date: params.start_date,
    end_date: params.end_date,
    country: params.country,
    category_id: params.category_id,
    stock_code: params.stock_code,
    page: params.page || 1,
    page_size: params.page_size || 12,
  })
  return apiClient.get<AnalyticsSkuRankingsResponse>(`/api/v1/analytics/sku-rankings${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export async function fetchAnalyticsComparisons(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId
): Promise<AnalyticsComparisonsResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    period_type: params.period_type || 'mom',
    reference_date: params.end_date,
    country: params.country,
    category_id: params.category_id,
    stock_code: params.stock_code,
  })
  return apiClient.get<AnalyticsComparisonsResponse>(`/api/v1/analytics/comparisons${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}
