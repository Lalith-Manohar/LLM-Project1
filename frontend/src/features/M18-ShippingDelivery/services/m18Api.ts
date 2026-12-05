import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  DispatchLabel,
  PackingSlip,
  PackingSlipCreatePayload,
  PaginatedShipmentResponse,
  PaginatedShippingOrderResponse,
  PickListResponse,
  Shipment,
  ShipmentCreatePayload,
  ShipmentStatusUpdatePayload,
  ShippingStatus,
} from '../types'

export function formatM18ApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    if (Array.isArray(err.detail)) {
      return err.detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          `${Array.isArray(d.loc) ? d.loc.join('.') : 'Field'}: ${d.msg ?? 'Validation error'}`
        )
        .join('; ')
    }
    return err.message || 'Shipping API request failed.'
  }
  return err instanceof Error ? err.message : 'Unexpected network error.'
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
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

export const m18Api = {
  listShippingOrders(
    params: { search?: string; order_status?: string; page?: number; page_size?: number },
    workspace: WorkspaceId
  ) {
    return apiClient.get<PaginatedShippingOrderResponse>(
      `/api/v1/shipping/orders${buildQuery(params)}`,
      { headers: wsHeaders(workspace) }
    )
  },
  getPickList(orderId: number | undefined, workspace: WorkspaceId) {
    return apiClient.get<PickListResponse>(
      `/api/v1/shipping/pick-lists${buildQuery({ order_id: orderId })}`,
      { headers: wsHeaders(workspace) }
    )
  },
  listShipments(
    params: {
      order_id?: number
      shipping_status?: ShippingStatus
      search?: string
      page?: number
      page_size?: number
    },
    workspace: WorkspaceId
  ) {
    return apiClient.get<PaginatedShipmentResponse>(
      `/api/v1/shipping${buildQuery(params)}`,
      { headers: wsHeaders(workspace) }
    )
  },
  getShipment(shipmentId: number, workspace: WorkspaceId) {
    return apiClient.get<Shipment>(`/api/v1/shipping/${shipmentId}`, {
      headers: wsHeaders(workspace),
    })
  },
  createShipment(payload: ShipmentCreatePayload, workspace: WorkspaceId) {
    return apiClient.post<Shipment>('/api/v1/shipping', payload, {
      headers: wsHeaders(workspace),
    })
  },
  generatePackingSlip(
    shipmentId: number,
    payload: PackingSlipCreatePayload | undefined,
    workspace: WorkspaceId
  ) {
    return apiClient.post<PackingSlip>(
      `/api/v1/shipping/${shipmentId}/packing-slip`,
      payload ?? {},
      { headers: wsHeaders(workspace) }
    )
  },
  getDispatchLabel(shipmentId: number, workspace: WorkspaceId) {
    return apiClient.get<DispatchLabel>(`/api/v1/shipping/${shipmentId}/label`, {
      headers: wsHeaders(workspace),
    })
  },
  updateShipmentStatus(
    shipmentId: number,
    payload: ShipmentStatusUpdatePayload,
    workspace: WorkspaceId
  ) {
    return apiClient.patch<Shipment>(`/api/v1/shipping/${shipmentId}/status`, payload, {
      headers: wsHeaders(workspace),
    })
  },
}
