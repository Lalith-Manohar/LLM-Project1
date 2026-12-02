import type { WorkspaceId } from '@/types/workspace'

export type MovementType =
  | 'adjustment'
  | 'purchase_receipt'
  | 'sale_fulfillment'
  | 'return_restock'
  | 'damaged'
  | 'fulfillment_reversal'

export type MovementRefType =
  | 'onboarding'
  | 'manual'
  | 'order'
  | 'order_fulfillment'
  | 'purchase_order'
  | 'return'

export type MovementSortBy =
  | 'created_at'
  | 'id'
  | 'movement_type'
  | 'quantity_delta'
  | 'resulting_quantity'
  | 'stock_code'

export type SortDir = 'asc' | 'desc'

export interface MovementItem {
  id: number
  product_id: number
  stock_code: string
  product_description: string
  movement_type: MovementType
  quantity_delta: string
  previous_quantity: string
  resulting_quantity: string
  reference_type: MovementRefType
  reference_id: number | null
  reason: string | null
  selected_workspace: WorkspaceId | null
  action_source: string
  operator_ref: string | null
  created_at: string
}

export interface PaginatedMovementResponse {
  items: MovementItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface MovementListParams {
  page?: number
  page_size?: number
  product_id?: number
  movement_type?: MovementType
  reference_type?: MovementRefType
  reference_id?: number
  selected_workspace?: WorkspaceId
  date_from?: string
  date_to?: string
  sort_by?: MovementSortBy
  sort_dir?: SortDir
}
