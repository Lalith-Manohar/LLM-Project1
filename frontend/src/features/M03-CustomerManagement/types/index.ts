export interface Customer {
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
  created_at: string
  updated_at: string
}

export interface PaginatedCustomerResponse {
  items: Customer[]
  total: number
  page: number
  page_size: number
}

export interface CustomerCreatePayload {
  customer_name: string
  phone?: string
  email?: string
  billing_address: string
  shipping_address?: string
  city: string
  state?: string
  postal_code: string
  country?: string
}

export type CustomerUpdatePayload = Partial<CustomerCreatePayload>
