import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  PaginatedPurchaseOrderResponse,
  ProcurementSettings,
  ProcurementSettingsUpdatePayload,
  PurchaseOrder,
  PurchaseOrderActionPayload,
  PurchaseOrderCreatePayload,
  PurchaseOrderListParams,
  PurchaseOrderReceivePayload,
  PurchaseOrderReceiveResponse,
  PurchaseOrderRejectPayload,
  PurchaseOrderUpdatePayload,
  SimulatorCalculateRequest,
  SimulatorCalculateResponse,
} from '../types'

export function formatM11ApiError(err: unknown): {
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
    return { status: err.status, message: err.message || 'M11 API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M11 API.',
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

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function listPurchaseOrders(
  params: PurchaseOrderListParams,
  workspace: WorkspaceId
): Promise<PaginatedPurchaseOrderResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    supplier_id: params.supplier_id,
    order_status: params.order_status,
    split_review_flagged: params.split_review_flagged,
  })
  return apiClient.get<PaginatedPurchaseOrderResponse>(`/api/v1/purchase-orders${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function getPurchaseOrder(poId: number, workspace: WorkspaceId): Promise<PurchaseOrder> {
  return apiClient.get<PurchaseOrder>(`/api/v1/purchase-orders/${poId}`, {
    headers: wsHeaders(workspace),
  })
}

export function createPurchaseOrder(
  payload: PurchaseOrderCreatePayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.post<PurchaseOrder>(
    '/api/v1/purchase-orders',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function updatePurchaseOrder(
  poId: number,
  payload: PurchaseOrderUpdatePayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.put<PurchaseOrder>(
    `/api/v1/purchase-orders/${poId}`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function submitPurchaseOrder(
  poId: number,
  payload: PurchaseOrderActionPayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.post<PurchaseOrder>(
    `/api/v1/purchase-orders/${poId}/submit`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function approvePurchaseOrder(
  poId: number,
  payload: PurchaseOrderActionPayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.post<PurchaseOrder>(
    `/api/v1/purchase-orders/${poId}/approve`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function rejectPurchaseOrder(
  poId: number,
  payload: PurchaseOrderRejectPayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.post<PurchaseOrder>(
    `/api/v1/purchase-orders/${poId}/reject`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function cancelPurchaseOrder(
  poId: number,
  payload: PurchaseOrderActionPayload,
  workspace: WorkspaceId
): Promise<PurchaseOrder> {
  return apiClient.post<PurchaseOrder>(
    `/api/v1/purchase-orders/${poId}/cancel`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function receivePurchaseOrder(
  poId: number,
  payload: PurchaseOrderReceivePayload,
  workspace: WorkspaceId
): Promise<PurchaseOrderReceiveResponse> {
  return apiClient.post<PurchaseOrderReceiveResponse>(
    `/api/v1/purchase-orders/${poId}/receive`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function getProcurementSettings(workspace: WorkspaceId): Promise<ProcurementSettings> {
  return apiClient.get<ProcurementSettings>('/api/v1/settings/procurement', {
    headers: wsHeaders(workspace),
  })
}

export function updateProcurementSettings(
  payload: ProcurementSettingsUpdatePayload,
  workspace: WorkspaceId
): Promise<ProcurementSettings> {
  return apiClient.put<ProcurementSettings>(
    '/api/v1/settings/procurement',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function calculateSimulation(
  payload: SimulatorCalculateRequest,
  workspace: WorkspaceId
): Promise<SimulatorCalculateResponse> {
  return apiClient.post<SimulatorCalculateResponse>('/api/v1/simulator/calculate', payload, {
    headers: wsHeaders(workspace),
  })
}
