import type { WorkspaceId } from '@/types/workspace'

export type POStatus =
  | 'draft'
  | 'submitted'
  | 'approved'
  | 'rejected'
  | 'partially_received'
  | 'received'
  | 'cancelled'

export type ApprovalTier = 'tier1_routine' | 'tier2_store_manager'

export interface PurchaseOrderItemInput {
  product_id: number
  supplier_product_id?: number | null
  uom_code: string
  ordered_quantity: string
  unit_cost?: string | null
}

export interface PurchaseOrderCreatePayload {
  supplier_id: number
  order_date?: string | null
  expected_delivery_date?: string | null
  items: PurchaseOrderItemInput[]
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PurchaseOrderUpdatePayload {
  supplier_id?: number | null
  order_date?: string | null
  expected_delivery_date?: string | null
  items?: PurchaseOrderItemInput[] | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PurchaseOrderActionPayload {
  review_notes?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PurchaseOrderRejectPayload {
  review_notes: string
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PurchaseOrderItem {
  id: number
  purchase_order_id: number
  supplier_id: number
  product_id: number
  supplier_product_id: number | null
  supplier_product_code_snapshot: string | null
  lead_time_days_snapshot: number | null
  moq_snapshot: string | null
  uom_code: string
  ordered_quantity: string
  received_quantity: string
  base_uom_conversion_factor: string
  base_uom_ordered_quantity: string
  base_uom_received_quantity: string
  unit_cost: string
  line_total: string
}

export interface PurchaseOrderApproval {
  id: number
  purchase_order_id: number
  decision_event: string
  approval_tier: ApprovalTier | null
  po_total_cost: string
  tier1_limit_snapshot: string | null
  escalation_reason: string | null
  split_review_flagged: boolean
  review_notes: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  event_at: string
}

export interface PurchaseOrder {
  id: number
  po_number: string
  supplier_id: number
  order_status: POStatus
  order_date: string
  expected_delivery_date: string | null
  currency_code: string
  total_cost: string
  approval_tier: ApprovalTier | null
  applied_tier1_limit: string | null
  escalation_required: boolean
  escalation_reason: string | null
  split_review_flagged: boolean
  created_workspace: string | null
  created_action_source: string
  created_operator_ref: string | null
  reviewed_workspace: string | null
  reviewed_action_source: string | null
  reviewed_operator_ref: string | null
  review_notes: string | null
  reviewed_at: string | null
  created_at: string
  updated_at: string
  items: PurchaseOrderItem[]
  approvals: PurchaseOrderApproval[]
}

export interface PaginatedPurchaseOrderResponse {
  items: PurchaseOrder[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface PurchaseOrderListParams {
  page?: number
  page_size?: number
  supplier_id?: number
  order_status?: POStatus
  split_review_flagged?: boolean
}

export interface PurchaseOrderReceiveItemInput {
  purchase_order_item_id: number
  quantity_received: string
}

export interface PurchaseOrderReceivePayload {
  items: PurchaseOrderReceiveItemInput[]
  notes?: string | null
  idempotency_key?: string | null
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export interface PurchaseOrderReceiptItem {
  id: number
  purchase_order_item_id: number
  quantity_received: string
  base_uom_quantity_received: string
}

export interface PurchaseOrderReceipt {
  id: number
  purchase_order_id: number
  receipt_number: string
  idempotency_key: string
  notes: string | null
  selected_workspace: string | null
  action_source: string
  operator_ref: string | null
  received_at: string
  items: PurchaseOrderReceiptItem[]
}

export interface PurchaseOrderReceiveResponse {
  purchase_order: PurchaseOrder
  receipt: PurchaseOrderReceipt
  movement_ids: number[]
}

export interface ProcurementSettings {
  po_tier1_approval_limit: string
  po_split_window_days: number
  po_split_count_threshold: number
}

export interface ProcurementSettingsUpdatePayload {
  po_tier1_approval_limit?: string
  po_split_window_days?: number
  po_split_count_threshold?: number
  selected_workspace?: WorkspaceId
  action_source?: 'UI' | 'API' | 'SYSTEM' | 'IMPORT'
  operator_ref?: string | null
}

export type ForecastHorizon = 7 | 15 | 30 | 90
export type LeadTimeRiskStatus = 'LOW' | 'AT_RISK' | 'UNAVAILABLE'

export interface SimulatorCalculateRequest {
  product_id: number
  supplier_id?: number | null
  forecast_horizon_days: ForecastHorizon
  forecast_override?: string | null
  safety_factor_override?: string | null
  lead_time_override_days?: number | null
  simulated_po_quantity: string
}

export interface SimulatorCalculateResponse {
  product_id: number
  stock_code: string
  description: string
  supplier_id: number | null
  physical_stock: string
  reserved_stock: string
  available_stock: string
  incoming_stock: string
  projected_available_stock: string
  forecast_horizon_days: number
  forecast_demand: string
  forecast_source: string
  lead_time_days: number | null
  lead_time_source: string
  safety_factor: string
  lead_time_demand: string | null
  replenishment_risk_threshold: string | null
  suggested_po_quantity: number | null
  simulated_po_quantity: string
  simulated_ending_stock: string | null
  lead_time_risk_status: LeadTimeRiskStatus
  explanation: string
}
