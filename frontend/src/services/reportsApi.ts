import { API_BASE_URL, ApiError, apiRequest } from '@/services/api/client'
import type { ExportFormat, ReportFilterParams, ReportPreviewResponse } from '@/types/sys04'

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      qs.set(key, String(value))
    }
  }
  const encoded = qs.toString()
  return encoded ? `?${encoded}` : ''
}

function workspaceHeaders(workspace?: string | null): Record<string, string> {
  return workspace ? { 'X-NEXORA-Workspace': workspace } : {}
}

export const reportsApi = {
  previewReport(
    params: ReportFilterParams,
    workspace?: string | null,
    signal?: AbortSignal,
  ): Promise<ReportPreviewResponse> {
    const query = buildQuery({
      report_type: params.report_type,
      start_date: params.start_date,
      end_date: params.end_date,
      source_origin: params.source_origin,
      status: params.status,
      stock_code: params.stock_code?.trim() || undefined,
      limit: params.limit,
      offset: params.offset,
    })
    return apiRequest<ReportPreviewResponse>(`/api/v1/reports${query}`, {
      headers: workspaceHeaders(workspace),
      signal,
    })
  },

  async exportReport(
    params: ReportFilterParams,
    format: ExportFormat,
    workspace?: string | null,
  ): Promise<{ blob: Blob; filename: string }> {
    const query = buildQuery({
      report_type: params.report_type,
      format,
      start_date: params.start_date,
      end_date: params.end_date,
      source_origin: params.source_origin,
      status: params.status,
      stock_code: params.stock_code?.trim() || undefined,
    })
    const res = await fetch(`${API_BASE_URL}/api/v1/reports/export${query}`, {
      headers: workspaceHeaders(workspace),
    })
    if (!res.ok) {
      const payload = await res.json().catch(() => undefined)
      const detail =
        typeof payload === 'object' && payload !== null && 'detail' in payload
          ? (payload as { detail: unknown }).detail
          : payload
      const message =
        typeof detail === 'string' && detail
          ? detail
          : `Export failed with status ${res.status}`
      throw new ApiError(res.status, message, detail)
    }
    const blob = await res.blob()
    return {
      blob,
      filename: `nexora_${params.report_type}_report.${format}`,
    }
  },
}
