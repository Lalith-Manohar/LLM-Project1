import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type { Order, OrderCreatePayload, PaginatedOrderResponse } from '../types'

export function formatM05ApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    if (Array.isArray(err.detail)) {
      return err.detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(d.loc) ? d.loc.join('.') : 'Field'}: ${d.msg ?? 'Validation error'}`
        )
        .join('; ')
    }
    return err.message || 'Order API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected network error.'
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  }
  const str = qs.toString()
  return str ? `?${str}` : ''
}

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export const m05Api = {
  listOrders(params: { order_status?: string; search?: string; page?: number; page_size?: number }, workspace: WorkspaceId) {
    return apiClient.get<PaginatedOrderResponse>(`/api/v1/orders${buildQuery(params)}`, {
      headers: wsHeaders(workspace),
    })
  },
  createOrder(payload: OrderCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<Order>('/api/v1/orders', payload, { headers: wsHeaders(workspace) })
  },
  confirmOrder(orderId: number, workspace: WorkspaceId) {
    return apiClient.post<Order>(`/api/v1/orders/${orderId}/confirm`, {}, { headers: wsHeaders(workspace) })
  },
  fulfillOrder(
    orderId: number,
    payload: { idempotency_key: string; items: Array<{ order_item_id: number; quantity_fulfilled: string }> },
    workspace: WorkspaceId
  ) {
    return apiClient.post<Order>(`/api/v1/orders/${orderId}/fulfill`, payload, {
      headers: wsHeaders(workspace),
    })
  },
  reverseFulfillment(
    orderId: number,
    fulfillmentId: number,
    payload: { idempotency_key: string; reason: string },
    workspace: WorkspaceId
  ) {
    return apiClient.post<Order>(`/api/v1/orders/${orderId}/fulfillments/${fulfillmentId}/reverse`, payload, {
      headers: wsHeaders(workspace),
    })
  },
  cancelOrder(orderId: number, reason: string, workspace: WorkspaceId) {
    return apiClient.post<Order>(
      `/api/v1/orders/${orderId}/cancel`,
      { reason },
      { headers: wsHeaders(workspace) }
    )
  },
}
