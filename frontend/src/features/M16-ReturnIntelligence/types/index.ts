import type { WorkspaceId } from '@/types/workspace'

export type ReturnClassification = 'excess_stock' | 'defective' | 'damaged' | 'other'
export type ReturnDisposition = 'restock' | 'damaged'
export type ReturnStatus = 'requested' | 'approved' | 'completed' | 'rejected'

export interface ReturnItemCreateInput {
  order_item_id?: number | null
  product_id: number
  quantity: string
  return_classification: ReturnClassification
  disposition: ReturnDisposition
  reason: string
}

export interface ReturnCreatePayload {
  order_id?: number | null
  sale_id?: number | null
  invoice_id?: number | null
  idempotency_key?: string | null
  items: ReturnItemCreateInput[]
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface ReturnItem {
  id: number
  return_id: number
  order_id: number | null
  order_item_id: number | null
  product_id: number
  uom_code: string
  quantity: string
  base_uom_conversion_factor: string
  base_uom_quantity: string
  unit_price: string
  line_refund: string
  return_classification: ReturnClassification
  disposition: ReturnDisposition
  reason: string
}

export interface ReturnRecord {
  id: number
  return_number: string
  idempotency_key: string | null
  order_id: number | null
  sale_id: number | null
  invoice_id: number | null
  return_status: ReturnStatus
  currency_code: string
  total_refund_amount: string
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
  completed_at: string | null
  items: ReturnItem[]
}

export interface PaginatedReturnResponse {
  items: ReturnRecord[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface ReturnListParams {
  page?: number
  page_size?: number
  order_id?: number
  disposition?: ReturnDisposition
  return_classification?: ReturnClassification
  date_from?: string
  date_to?: string
}

export interface ReturnSummarySkuItem {
  product_id: number
  stock_code: string
  description: string
  returned_units: string
  restocked_units: string
  damaged_units: string
  refund_amount: string
}

export interface ReturnIntelligenceSummaryResponse {
  total_returns: number
  total_returned_units: string
  restocked_units: string
  damaged_units: string
  total_refund_amount: string
  currency_code: string
  sku_breakdown: ReturnSummarySkuItem[]
}
