/**
 * M03 Customer Management TypeScript contracts.
 * Aligned with backend/app/schemas/customer.py and API_DOCUMENTATION.md v2.1 Section 7.6.
 */

export interface CustomerCreate {
  customer_name: string
  billing_address: string
  city: string
  postal_code: string
  country?: string
  state?: string | null
  phone?: string | null
  email?: string | null
  shipping_address?: string | null
  uci_customer_ref?: string | null
  operator_ref?: string | null
}

export interface CustomerUpdate {
  customer_name?: string
  billing_address?: string
  city?: string
  postal_code?: string
  country?: string
  state?: string | null
  phone?: string | null
  email?: string | null
  shipping_address?: string | null
  uci_customer_ref?: string | null
  operator_ref?: string | null
}

export interface CustomerStatusUpdate {
  is_active: boolean
  operator_ref?: string | null
}

export interface CustomerResponse {
  id: number
  uci_customer_ref: string | null
  customer_name: string
  phone: string | null
  email: string | null
  billing_address: string
  shipping_address: string | null
  city: string
  state: string | null
  postal_code: string
  country: string
  is_active: boolean
  selected_workspace: string | null
  action_source: string | null
  operator_ref: string | null
  created_at: string
  updated_at: string
}

export interface CustomerListResponse {
  items: CustomerResponse[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface CustomerListParams {
  search?: string
  country?: string
  is_active?: boolean
  page?: number
  page_size?: number
}
