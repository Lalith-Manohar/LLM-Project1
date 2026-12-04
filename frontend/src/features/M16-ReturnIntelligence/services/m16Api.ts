import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  PaginatedReturnResponse,
  ReturnCreatePayload,
  ReturnIntelligenceSummaryResponse,
  ReturnListParams,
  ReturnRecord,
} from '../types'

export function formatM16ApiError(err: unknown): {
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
    return { status: err.status, message: err.message || 'M16 Returns API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M16 API.',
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

export function listReturns(
  params: ReturnListParams,
  workspace: WorkspaceId
): Promise<PaginatedReturnResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    order_id: params.order_id,
    disposition: params.disposition,
    return_classification: params.return_classification,
    date_from: params.date_from,
    date_to: params.date_to,
  })
  return apiClient.get<PaginatedReturnResponse>(`/api/v1/returns${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function getReturn(returnId: number, workspace: WorkspaceId): Promise<ReturnRecord> {
  return apiClient.get<ReturnRecord>(`/api/v1/returns/${returnId}`, {
    headers: wsHeaders(workspace),
  })
}

export function createReturn(
  payload: ReturnCreatePayload,
  workspace: WorkspaceId
): Promise<ReturnRecord> {
  return apiClient.post<ReturnRecord>(
    '/api/v1/returns',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function getReturnSummary(
  workspace: WorkspaceId
): Promise<ReturnIntelligenceSummaryResponse> {
  return apiClient.get<ReturnIntelligenceSummaryResponse>('/api/v1/intelligence/returns/summary', {
    headers: wsHeaders(workspace),
  })
}
