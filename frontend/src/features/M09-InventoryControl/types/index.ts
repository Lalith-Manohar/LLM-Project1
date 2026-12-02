import type { WorkspaceId } from '@/types/workspace'

export type StockStatus = 'in_stock' | 'low_stock' | 'out_of_stock' | 'inactive'
export type MovementType = 'adjustment' | 'damaged'
export type InventorySortBy =
  | 'stock_code'
  | 'description'
  | 'physical_stock'
  | 'reserved_stock'
  | 'available_stock'
  | 'incoming_stock'
  | 'projected_available_stock'
  | 'minimum_stock'
  | 'updated_at'
export type SortDir = 'asc' | 'desc'

export interface InventoryStockItem {
  inventory_id: number
  product_id: number
  stock_code: string
  description: string
  category_id: number | null
  category_name: string | null
  base_uom: string
  is_active: boolean
  is_uci_baseline: boolean
  physical_stock: string
  reserved_stock: string
  available_stock: string
  incoming_stock: string
  projected_available_stock: string
  minimum_stock: string
  safety_factor: string
  stock_status: StockStatus
  updated_at: string
}

export interface InventorySummary {
  total_inventory_items: number
  physical_stock: string
  reserved_stock: string
  available_stock: string
  incoming_stock: string
  projected_available_stock: string
}

export interface PaginatedInventoryResponse {
  items: InventoryStockItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
  summary: InventorySummary
}

export interface InventoryListParams {
  page?: number
  page_size?: number
  search?: string
  category_id?: number
  is_active?: boolean
  stock_status?: StockStatus
  low_stock_only?: boolean
  sort_by?: InventorySortBy
  sort_dir?: SortDir
}

export interface InventoryAdjustmentPayload {
  product_id: number
  quantity_delta: string
  movement_type: MovementType
  reason: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface InventoryAdjustmentResponse {
  inventory: InventoryStockItem
  movement_id: number
  movement_type: string
  quantity_delta: string
  previous_quantity: string
  resulting_quantity: string
  reason: string
  audit_log_id: number
}

export interface InventorySettingsPayload {
  minimum_stock?: string
  safety_factor?: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface CategoryOption {
  id: number
  name: string
  is_active: boolean
}
