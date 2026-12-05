export type ShippingStatus = 'pending' | 'packed' | 'dispatched' | 'delivered' | 'cancelled'

export interface ShipmentItemCreatePayload {
  order_item_id: number
  order_fulfillment_item_id?: number
  quantity: string
}

export interface ShipmentCreatePayload {
  order_id: number
  order_fulfillment_id?: number
  invoice_id?: number
  delivery_method?: string
  internal_tracking_ref?: string
  items: ShipmentItemCreatePayload[]
  operator_ref?: string
}

export interface ShipmentStatusUpdatePayload {
  shipping_status: ShippingStatus
  internal_tracking_ref?: string
  delivery_method?: string
  notes?: string
  operator_ref?: string
}

export interface PackingSlipCreatePayload {
  operator_ref?: string
}

export interface ShipmentItem {
  id: number
  order_id: number
  shipment_id: number
  order_item_id: number
  order_fulfillment_id: number | null
  order_fulfillment_item_id: number | null
  product_id: number | null
  stock_code: string | null
  description: string | null
  uom_code: string | null
  quantity: string
  base_uom_quantity: string
}

export interface ShipmentEvent {
  id: number
  shipment_id: number
  status: ShippingStatus
  notes: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  event_at: string
}

export interface PackingSlip {
  id: number
  shipment_id: number
  shipment_number: string | null
  order_id: number | null
  order_number: string | null
  shipping_address: string | null
  delivery_method: string | null
  slip_number: string
  revision_no: number
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  generated_at: string
  items: ShipmentItem[]
}

export interface Shipment {
  id: number
  shipment_number: string
  order_id: number
  order_number: string | null
  order_fulfillment_id: number | null
  invoice_id: number | null
  shipping_address: string
  delivery_method: string
  shipping_status: ShippingStatus
  internal_tracking_ref: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
  updated_at: string
  items: ShipmentItem[]
  events: ShipmentEvent[]
  packing_slips: PackingSlip[]
}

export interface PaginatedShipmentResponse {
  items: Shipment[]
  total: number
  page: number
  page_size: number
}

export interface ShippingOrderItemSummary {
  order_item_id: number
  product_id: number
  stock_code: string
  description: string
  uom_code: string
  ordered_quantity: string
  fulfilled_quantity: string
  shipped_quantity: string
  remaining_to_ship: string
}

export interface ShippingOrderSummary {
  order_id: number
  order_number: string
  customer_id: number
  customer_name: string
  order_status: string
  resolved_shipping_address: string | null
  shipment_count: number
  items: ShippingOrderItemSummary[]
}

export interface PaginatedShippingOrderResponse {
  items: ShippingOrderSummary[]
  total: number
  page: number
  page_size: number
}

export interface PickListItem {
  product_id: number
  stock_code: string
  description: string
  uom_code: string
  total_quantity_to_pick: string
  total_base_uom_quantity: string
  shipment_count: number
  shipment_numbers: string[]
}

export interface PickListResponse {
  pending_shipment_count: number
  items: PickListItem[]
}

export interface DispatchLabel {
  shipment_id: number
  shipment_number: string
  order_id: number
  order_number: string
  shipping_address: string
  delivery_method: string
  internal_tracking_ref: string | null
  shipping_status: ShippingStatus
  total_items: number
  generated_at: string
}
