export interface SaleItem {
  id: number
  transaction_id: number
  product_id: number
  uom_code: string
  quantity: string
  base_uom_conversion_factor: string
  base_uom_quantity: string
  unit_price: string
  line_total: string
}

export interface Sale {
  id: number
  invoice_number: string
  order_id: number | null
  customer_id: number | null
  transaction_date: string
  country: string
  transaction_type: string
  source_origin: string
  currency_code: string
  tax_rate: string
  tax_amount: string
  total_amount: string
  status: string
  created_at: string
  items: SaleItem[]
}

export interface PaginatedSaleResponse {
  items: Sale[]
  total: number
  page: number
  page_size: number
}

export interface SalesSummary {
  source_origin: string
  currency_code: string
  gross_units: string
  cancellation_units: string
  return_units: string
  net_units: string
  net_revenue: string
  transaction_count: number
}

export interface SaleCreatePayload {
  customer_id?: number
  country: string
  tax_rate?: string
  items: Array<{
    product_id: number
    uom_code?: string
    quantity: string
    unit_price?: string
  }>
}
