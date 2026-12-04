import type { WorkspaceId } from '@/types/workspace'

export type PaymentMethod = 'cash' | 'card_manual' | 'bank_transfer' | 'cheque' | 'other'
export type InvoicePaymentStatus =
  | 'unpaid'
  | 'partially_paid'
  | 'paid'
  | 'partially_credited'
  | 'fully_credited'
  | 'refunded'
export type RefundStatus = 'pending' | 'reconciliation_required' | 'completed' | 'cancelled'

export interface InvoiceItemCreateInput {
  product_id: number
  order_item_id?: number | null
  description?: string | null
  uom_code?: string
  quantity: string
  unit_price?: string | null
}

export interface InvoiceCreatePayload {
  customer_id: number
  order_id?: number | null
  order_fulfillment_id?: number | null
  invoice_date?: string | null
  idempotency_key?: string | null
  items: InvoiceItemCreateInput[]
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface InvoiceItem {
  id: number
  invoice_id: number
  order_id: number | null
  order_item_id: number | null
  product_id: number
  description: string
  uom_code: string
  quantity: string
  base_uom_conversion_factor: string
  base_uom_quantity: string
  unit_price: string
  line_total: string
}

export interface Invoice {
  id: number
  invoice_number: string
  idempotency_key: string | null
  order_id: number | null
  order_fulfillment_id: number | null
  customer_id: number
  billing_snapshot: Record<string, string | null>
  currency_code: string
  invoice_date: string
  subtotal: string
  tax_rate: string
  tax_amount: string
  grand_total: string
  amount_paid: string
  payment_status: InvoicePaymentStatus
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
  items: InvoiceItem[]
}

export interface PaginatedInvoiceResponse {
  items: Invoice[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface InvoiceListParams {
  page?: number
  page_size?: number
  customer_id?: number
  payment_status?: InvoicePaymentStatus
  search?: string
  date_from?: string
  date_to?: string
}

export interface FinanceSettings {
  default_tax_rate: string
  currency_code: string
}

export interface FinanceSettingsUpdatePayload {
  default_tax_rate: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PaymentCreatePayload {
  amount: string
  payment_method: PaymentMethod
  payment_date?: string | null
  payment_reference?: string | null
  notes?: string | null
  idempotency_key?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PaymentRecord {
  id: number
  invoice_id: number
  idempotency_key: string | null
  payment_reference: string | null
  currency_code: string
  amount: string
  payment_method: PaymentMethod
  payment_date: string
  notes: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
}

export interface CreditNoteCreatePayload {
  invoice_id: number
  return_id?: number | null
  amount?: string | null
  reason: string
  idempotency_key?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface CreditNote {
  id: number
  credit_note_number: string
  idempotency_key: string | null
  invoice_id: number
  return_id: number | null
  currency_code: string
  amount: string
  reason: string
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  created_at: string
}

export interface PaginatedCreditNoteResponse {
  items: CreditNote[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface RefundCreatePayload {
  invoice_id: number
  credit_note_id: number
  amount: string
  refund_method: PaymentMethod
  refund_reference?: string | null
  payout_batch_ref?: string | null
  notes?: string | null
  idempotency_key?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface RefundRecord {
  id: number
  refund_number: string
  idempotency_key: string
  payout_batch_ref: string | null
  invoice_id: number
  credit_note_id: number
  currency_code: string
  amount: string
  refund_method: PaymentMethod
  refund_reference: string | null
  refund_status: RefundStatus
  notes: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  refunded_at: string | null
  cancelled_at: string | null
  created_at: string
}

export interface PaginatedRefundResponse {
  items: RefundRecord[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface FinanceReconciliationResponse {
  currency_code: string
  invoice_count: number
  total_invoiced: string
  total_paid: string
  total_credited: string
  total_refunded: string
  outstanding_collectible_balance: string
}
