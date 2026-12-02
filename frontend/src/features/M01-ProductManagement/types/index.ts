import type { WorkspaceId } from '@/types/workspace'

export type ProductSortField = 'stock_code' | 'description' | 'current_unit_price' | 'created_at'
export type SortDirection = 'asc' | 'desc'

export interface Product {
  id: number
  stock_code: string
  description: string
  category_id: number | null
  base_uom: string
  allow_fractional_qty: boolean
  current_unit_price: string
  currency_code: string
  lifecycle_stage: string
  is_uci_baseline: boolean
  is_active: boolean
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
  updated_at: string
}

export interface PaginatedProductResponse {
  items: Product[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface ProductListParams {
  page?: number
  page_size?: number
  search?: string
  category_id?: number
  is_active?: boolean
  is_uci_baseline?: boolean
  min_price?: string
  max_price?: string
  sort_by?: ProductSortField
  sort_dir?: SortDirection
}

export interface ProductCreatePayload {
  stock_code: string
  description: string
  category_id?: number | null
  base_uom: string
  allow_fractional_qty: boolean
  current_unit_price: string
  currency_code?: string
  is_uci_baseline?: boolean
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface ProductUpdatePayload {
  description: string
  category_id?: number | null
  base_uom?: string
  allow_fractional_qty?: boolean
  current_unit_price: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface ProductStatusPayload {
  is_active: boolean
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface UomConversion {
  id: number
  product_id: number
  uom_code: string
  conversion_to_base: string
  effective_from: string
  effective_to: string | null
  is_active: boolean
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
}

export interface UomConversionCreatePayload {
  uom_code: string
  conversion_to_base: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface Category {
  id: number
  name: string
  description: string | null
  is_active: boolean
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
  updated_at: string
}

export interface PaginatedCategoryResponse {
  items: Category[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface CategoryListParams {
  page?: number
  page_size?: number
  search?: string
  is_active?: boolean
}

export interface CategoryCreatePayload {
  name: string
  description?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface CategoryUpdatePayload {
  name: string
  description?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}

export interface CategoryStatusPayload {
  is_active: boolean
  selected_workspace?: WorkspaceId
  action_source?: 'UI'
  operator_ref?: string
}
