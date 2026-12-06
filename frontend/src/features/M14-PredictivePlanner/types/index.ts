export type RiskStatus = 'CRITICAL' | 'ELEVATED' | 'SAFE' | 'UNAVAILABLE'

export interface StockMetrics {
  physical_stock: number
  reserved_stock: number
  available_stock: number
  incoming_stock: number
  projected_available_stock: number
  minimum_stock: number
  safety_factor: number
}

export interface SupplierLeadTimeInfo {
  supplier_id: number | null
  supplier_name: string | null
  supplier_product_id: number | null
  lead_time_days: number | null
  lead_time_source: 'supplier_products' | 'suppliers' | 'unavailable'
  minimum_order_quantity: number | null
  purchase_price: number | null
  currency_code: string
  is_preferred: boolean
}

export interface ReplenishmentCalculation {
  forecast_horizon_days: number
  forecast_demand: number
  daily_demand_rate: number
  lead_time_demand: number | null
  safety_factor: number
  replenishment_risk_threshold: number | null
  recommended_reorder_qty: number
  days_of_cover_available: number | null
  days_of_cover_projected: number | null
  formula_notes: string
}

export interface PurchasePlannerHandoff {
  product_id: number
  stock_code: string
  description: string
  supplier_id: number | null
  supplier_name: string | null
  supplier_product_id: number | null
  recommended_qty: number
  suggested_order_qty: number
  uom_code: string
  estimated_unit_cost: number | null
  estimated_total_cost: number | null
  currency_code: string
  risk_status: RiskStatus
  notes: string
}

export interface PlannerSkuEvaluation {
  product_id: number
  stock_code: string
  description: string
  is_active: boolean
  is_uci_baseline: boolean
  base_uom: string
  stock_metrics: StockMetrics
  supplier_info: SupplierLeadTimeInfo
  forecast_predictions: Record<string, number>
  forecast_source: 'ml_historical' | 'persisted_mysql' | 'operational_fallback'
  risk_status: RiskStatus
  horizon_risk_note: string | null
  calculation: ReplenishmentCalculation
  handoff_payload: PurchasePlannerHandoff
}

export interface PlannerRecommendationsSummary {
  total_evaluated: number
  critical_count: number
  elevated_count: number
  safe_count: number
  unavailable_count: number
  horizon_days: number
  evaluated_at: string
}

export interface PlannerRecommendationsResponse {
  summary: PlannerRecommendationsSummary
  items: PlannerSkuEvaluation[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface EvaluateSkuResponse {
  evaluation: PlannerSkuEvaluation
  persisted_forecast_id: number | null
}

export interface InventoryRecommendRequest {
  stock_code: string
  current_stock: number
  lead_time_days: number
  review_period_days: number
  safety_stock_days: number
  use_experimental?: boolean
}

export interface InventoryRecommendResponse {
  stock_code: string
  current_stock: number
  lead_time_days: number
  review_period_days: number
  coverage_period_days: number
  forecast_demand: number
  daily_demand_rate: number
  safety_stock_days: number
  safety_stock: number
  target_stock: number
  recommended_purchase_quantity: number
  stock_condition: RiskStatus | string
  recommendation: string
  calculation_explanation: string
  model_used: string
  timestamp: string
}

export interface PlannerRefreshRequest {
  horizon_days: number
  search?: string | null
}

export interface PlannerRefreshResponse {
  horizon_days: number
  evaluated_skus: number
  critical_risks: number
  elevated_risks: number
  safe_skus: number
  unavailable_skus: number
  alerts_created: number
  alerts_suppressed: number
  failures: string[]
  refreshed_at: string
}

export interface PurchaseSimulatorPrefill {
  product_id: number
  stock_code: string
  recommended_order_qty: number
  supplier_id?: number | null
  horizon_days?: number
}
