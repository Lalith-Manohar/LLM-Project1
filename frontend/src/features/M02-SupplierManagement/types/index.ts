export interface Supplier {
  id: number
  supplier_name: string
  contact_person: string | null
  email: string | null
  phone: string | null
  address: string | null
  lead_time_days: number | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface PaginatedSupplierResponse {
  items: Supplier[]
  total: number
  page: number
  page_size: number
}

export interface SupplierCreatePayload {
  supplier_name: string
  contact_person?: string
  email?: string
  phone?: string
  address?: string
  lead_time_days?: number
}

export interface SupplierUpdatePayload {
  supplier_name?: string
  contact_person?: string | null
  email?: string | null
  phone?: string | null
  address?: string | null
  lead_time_days?: number | null
}

export interface SupplierProduct {
  id: number
  supplier_id: number
  product_id: number
  supplier_product_code: string | null
  purchase_price: string
  currency_code: string
  lead_time_days: number | null
  minimum_order_quantity: string
  uom_code: string
  is_preferred: boolean
  is_active: boolean
  effective_from: string
  effective_to: string | null
}

export interface SupplierProductCreatePayload {
  product_id: number
  supplier_product_code?: string
  purchase_price: string
  lead_time_days?: number
  minimum_order_quantity?: string
  uom_code?: string
  is_preferred?: boolean
}

export interface SupplierProductUpdatePayload {
  purchase_price?: string
  lead_time_days?: number
  minimum_order_quantity?: string
  is_preferred?: boolean
}
