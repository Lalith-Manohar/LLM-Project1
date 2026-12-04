export interface CurrencySpendSummary {
  currency_code: string
  sales_count: number
  total_sales_amount: string | number
  invoice_count: number
  total_invoiced_amount: string | number
  total_credited_amount?: string | number
  net_invoiced_amount?: string | number
}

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
  selected_workspace?: string | null
  action_source?: string | null
  operator_ref?: string | null
  created_at: string
  updated_at: string
  spending_summary?: CurrencySpendSummary[] | null
}

export interface PaginatedCustomerResponse {
  items: Customer[]
  total: number
  page: number
  page_size: number
  total_pages?: number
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
  uci_customer_ref?: string
  operator_ref?: string
}

export interface CustomerUpdatePayload {
  customer_name?: string
  phone?: string | null
  email?: string | null
  billing_address?: string
  shipping_address?: string | null
  city?: string
  state?: string | null
  postal_code?: string
  country?: string
  uci_customer_ref?: string | null
  operator_ref?: string
}
