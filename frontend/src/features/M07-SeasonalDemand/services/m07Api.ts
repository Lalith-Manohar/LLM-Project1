import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  SeasonalityCompareParams,
  SeasonalityCompareResponse,
  SeasonalityDayOfWeekResponse,
  SeasonalityFilterParams,
  SeasonalityHeatmapResponse,
  SeasonalityMonthlyResponse,
} from '../types'

export function formatM07ApiError(err: unknown): {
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
    return { status: err.status, message: err.message || 'M07 Seasonality API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M07 API.',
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

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function fetchDayOfWeek(
  params: SeasonalityFilterParams,
  workspace: WorkspaceId
): Promise<SeasonalityDayOfWeekResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    start_date: params.start_date,
    end_date: params.end_date,
    stock_code: params.stock_code?.trim() || undefined,
    category_id: params.category_id,
  })
  return apiClient.get<SeasonalityDayOfWeekResponse>(
    `/api/v1/intelligence/seasonality/day-of-week${qs}`,
    { headers: wsHeaders(workspace) }
  )
}

export function fetchHeatmap(
  params: SeasonalityFilterParams,
  workspace: WorkspaceId
): Promise<SeasonalityHeatmapResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    start_date: params.start_date,
    end_date: params.end_date,
    stock_code: params.stock_code?.trim() || undefined,
    category_id: params.category_id,
  })
  return apiClient.get<SeasonalityHeatmapResponse>(
    `/api/v1/intelligence/seasonality/heatmap${qs}`,
    { headers: wsHeaders(workspace) }
  )
}

export function fetchMonthly(
  params: SeasonalityFilterParams,
  workspace: WorkspaceId
): Promise<SeasonalityMonthlyResponse> {
  const qs = buildQuery({
    source_origin: params.source_origin,
    start_date: params.start_date,
    end_date: params.end_date,
    stock_code: params.stock_code?.trim() || undefined,
    category_id: params.category_id,
    surge_threshold: params.surge_threshold,
  })
  return apiClient.get<SeasonalityMonthlyResponse>(
    `/api/v1/intelligence/seasonality/monthly${qs}`,
    { headers: wsHeaders(workspace) }
  )
}

export function fetchCompare(
  params: SeasonalityCompareParams,
  workspace: WorkspaceId
): Promise<SeasonalityCompareResponse> {
  const qs = buildQuery({
    period_a_start: params.period_a_start,
    period_a_end: params.period_a_end,
    period_b_start: params.period_b_start,
    period_b_end: params.period_b_end,
    source_origin: params.source_origin,
    stock_code: params.stock_code?.trim() || undefined,
    category_id: params.category_id,
  })
  return apiClient.get<SeasonalityCompareResponse>(
    `/api/v1/intelligence/seasonality/compare${qs}`,
    { headers: wsHeaders(workspace) }
  )
}
