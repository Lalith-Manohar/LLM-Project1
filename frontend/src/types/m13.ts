export type M13SourceOrigin = 'operational' | 'uci_historical'
export type M13CurrencyCode = 'INR' | 'GBP'
export type M13Granularity = 'day' | 'week' | 'month'
export type M13SkuNetRevenueStatus = 'reconciled' | 'partially_reconciled' | 'unavailable'
export type M13CorrelationStatus = 'computed' | 'zero_variance' | 'insufficient_data'
export type M13AnomalySeverity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type M13AnomalyIndicatorType =
  | 'catalog_price_deviation'
  | 'low_revenue_bulk'
  | 'm15_anomaly_context'

export interface M13FilterParams {
  source_origin?: M13SourceOrigin
  category_id?: number
  stock_code?: string
  start_date?: string
  end_date?: string
  min_price?: string
  max_price?: string
}

export interface M13RevenueFilterParams extends M13FilterParams {
  granularity?: M13Granularity
  limit?: number
}

export interface M13FilterContext {
  source_origin: M13SourceOrigin
  currency_code: M13CurrencyCode
  category_id: number | null
  stock_code: string | null
  start_date: string | null
  end_date: string | null
  min_price: string | number | null
  max_price: string | number | null
}

export interface PriceBandBucket {
  band_label: string
  band_min: string | number
  band_max: string | number
  line_count: number
  total_units: string | number
}

export interface PriceDistributionSummary {
  sample_count: number
  excluded_invalid_price_count: number
  min_price: string | number | null
  p25_price: string | number | null
  median_price: string | number | null
  mean_price: string | number | null
  p75_price: string | number | null
  max_price: string | number | null
}

export interface PriceHistoryPoint {
  observation_date: string
  stock_code: string
  description: string
  realized_unit_price: string | number
  quantity: string | number
  catalog_unit_price: string | number | null
}

export interface PriceAnomalyIndicator {
  indicator_type: M13AnomalyIndicatorType
  severity: M13AnomalySeverity
  stock_code: string
  description: string
  observation_date: string
  observed_unit_price: string | number | null
  baseline_unit_price: string | number | null
  deviation_pct: string | number | null
  quantity: string | number | null
  threshold_rule: string
  m15_anomaly_type: string | null
  read_only: boolean
}

export interface PriceDistributionResponse {
  filters: M13FilterContext
  has_data: boolean
  empty_state_reason: string | null
  distribution: PriceDistributionSummary
  price_bands: PriceBandBucket[]
  price_history: PriceHistoryPoint[]
  anomaly_indicators: PriceAnomalyIndicator[]
  disclaimer: string
}

export interface ComparativePriceRow {
  stock_code: string
  description: string
  catalog_unit_price: string | number | null
  avg_realized_unit_price: string | number | null
  latest_po_unit_cost: string | number | null
  realized_vs_catalog_diff_pct: string | number | null
  realized_margin_vs_po_pct: string | number | null
  total_units_sold: string | number
  observation_count: number
}

export interface CorrelationScatterPoint {
  stock_code: string
  unit_price: string | number
  quantity: string | number
  observation_date: string
}

export interface PriceCorrelationResponse {
  filters: M13FilterContext
  has_data: boolean
  empty_state_reason: string | null
  sample_count: number
  pearson_r: string | number | null
  correlation_status: M13CorrelationStatus
  scatter_sample: CorrelationScatterPoint[]
  comparative_pricing: ComparativePriceRow[]
  anomaly_indicators: PriceAnomalyIndicator[]
  disclaimer: string
}

export interface SkuRevenueRow {
  stock_code: string
  description: string
  gross_revenue: string | number
  return_deduction: string | number
  net_revenue: string | number | null
  net_revenue_status: M13SkuNetRevenueStatus
  units_sold: string | number
  avg_realized_unit_price: string | number | null
  latest_po_unit_cost: string | number | null
  revenue_share_pct: string | number
  cumulative_pareto_pct: string | number
}

export interface RevenueTrendPoint {
  period: string
  gross_revenue: string | number
  return_amount: string | number
  cancellation_amount: string | number
  net_revenue: string | number
  units_sold: string | number
}

export interface RevenueContributionSummary {
  total_gross_revenue: string | number
  total_allocated_return_deductions: string | number
  total_unallocated_credit_notes: string | number
  total_cancellation_amount: string | number
  total_net_revenue: string | number
  sku_count: number
  reconciliation_note: string
}

export interface RevenueContributionResponse {
  filters: M13FilterContext
  granularity: M13Granularity
  has_data: boolean
  empty_state_reason: string | null
  summary: RevenueContributionSummary
  sku_revenues: SkuRevenueRow[]
  revenue_trend: RevenueTrendPoint[]
  disclaimer: string
}

export interface M13CategoryOption {
  id: number
  name: string
}
