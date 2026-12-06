import { apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

export interface AuditLogItem {
  id: number
  timestamp: string
  module: string
  action: string
  entity_type: string
  entity_id: string | null
  outcome: string
  audit_tier: string
  action_source: string
  selected_workspace: string | null
  operator_ref: string | null
  correlation_id: string
  idempotency_key: string | null
  before_values: Record<string, unknown> | null
  after_values: Record<string, unknown> | null
  error_summary: string | null
}

export interface AuditLogListResponse {
  items: AuditLogItem[]
  total: number
  limit: number
  offset: number
  coverage_notice: string
  workspace_context: string | null
  correlation_id: string
}

export interface AuditOutboxStatusCounts {
  pending: number
  retrying: number
  delivered: number
  dead_letter: number
}

export interface AuditOutboxItem {
  id: number
  idempotency_key: string
  correlation_id: string
  status: string
  retry_count: number
  max_retries: number
  next_retry_at: string | null
  last_error: string | null
  created_at: string
  updated_at: string
  payload: Record<string, unknown>
}

export interface AuditOutboxListResponse {
  status_counts: AuditOutboxStatusCounts
  items: AuditOutboxItem[]
  total: number
  limit: number
  offset: number
  manual_replay_enabled: boolean
  manual_replay_notice: string
  workspace_context: string | null
  correlation_id: string
}

export interface AuditLogQueryParams {
  module?: string
  action?: string
  outcome?: string
  audit_tier?: string
  correlation_id?: string
  start_date?: string
  end_date?: string
  limit?: number
  offset?: number
}

export interface AuditOutboxQueryParams {
  status?: string
  correlation_id?: string
  limit?: number
  offset?: number
}

function buildQs(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      qs.set(key, String(value))
    }
  }
  const raw = qs.toString()
  return raw ? `?${raw}` : ''
}

export async function fetchAuditLogs(
  params: AuditLogQueryParams,
  workspace: WorkspaceId
): Promise<AuditLogListResponse> {
  const qs = buildQs({
    module: params.module?.trim(),
    action: params.action?.trim(),
    outcome: params.outcome?.trim(),
    audit_tier: params.audit_tier?.trim(),
    correlation_id: params.correlation_id?.trim(),
    start_date: params.start_date,
    end_date: params.end_date,
    limit: params.limit ?? 25,
    offset: params.offset ?? 0,
  })
  return apiClient.get<AuditLogListResponse>(`/api/v1/history${qs}`, {
    headers: { 'X-NEXORA-Workspace': workspace },
  })
}

export async function fetchAuditOutbox(
  params: AuditOutboxQueryParams,
  workspace: WorkspaceId
): Promise<AuditOutboxListResponse> {
  const qs = buildQs({
    status: params.status?.trim(),
    correlation_id: params.correlation_id?.trim(),
    limit: params.limit ?? 25,
    offset: params.offset ?? 0,
  })
  return apiClient.get<AuditOutboxListResponse>(`/api/v1/history/outbox${qs}`, {
    headers: { 'X-NEXORA-Workspace': workspace },
  })
}
