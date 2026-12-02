export interface OrderItem {
  id: number
  order_id: number
  product_id: number
  uom_code: string
  quantity: string
  fulfilled_quantity: string
  base_uom_quantity: string
  base_uom_fulfilled_quantity: string
  unit_price: string
  line_total: string
}

export interface OrderFulfillment {
  id: number
  order_id: number
  fulfillment_number: string
  idempotency_key: string
  fulfillment_status: string
  notes: string | null
  fulfilled_at: string
}

export interface Order {
  id: number
  order_number: string
  customer_id: number
  order_status: string
  order_demand_type: string
  requested_delivery_date: string | null
  is_censored_demand: boolean
  inventory_deducted: boolean
  currency_code: string
  subtotal: string
  notes: string | null
  confirmed_at: string | null
  cancelled_at: string | null
  created_at: string
  items: OrderItem[]
  fulfillments: OrderFulfillment[]
}

export interface PaginatedOrderResponse {
  items: Order[]
  total: number
  page: number
  page_size: number
}

export interface OrderCreatePayload {
  customer_id: number
  order_demand_type: 'recurring_replenishment' | 'one_time_bulk' | 'contract' | 'tender'
  requested_delivery_date?: string
  notes?: string
  items: Array<{ product_id: number; quantity: string; uom_code?: string }>
}
