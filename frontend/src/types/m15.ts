export type AnomalyType =
  | 'demand_spike'
  | 'demand_drop'
  | 'return_surge'
  | 'cancellation_surge'
  | 'rapid_depletion'
  | 'inventory_integrity'
  | 'procurement_variance'

export type DetectionMethod = 'deterministic_rule' | 'statistical_zscore' | 'hybrid'
export type AnomalySeverity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'

export interface AnomalyConfig {
  anomaly_rolling_window_days: number
  anomaly_min_sample_days: number
  anomaly_z_threshold: string | number
  anomaly_price_variance_pct: string | number
  anomaly_return_surge_ratio: string | number
  anomaly_cancel_surge_ratio: string | number
  anomaly_depletion_ratio: string | number
}

export interface AnomalyConfigUpdate {
  anomaly_rolling_window_days?: number
  anomaly_min_sample_days?: number
  anomaly_z_threshold?: string | number
  anomaly_price_variance_pct?: string | number
  anomaly_return_surge_ratio?: string | number
  anomaly_cancel_surge_ratio?: string | number
  anomaly_depletion_ratio?: string | number
}

export interface AnomalyEventItem {
  id: number
  product_id: number | null
  stock_code: string | null
  description: string | null
  reference_type: string | null
  reference_id: number | null
  anomaly_type: AnomalyType
  detection_method: DetectionMethod
  severity: AnomalySeverity
  detection_date: string
  observed_value: string | number
  expected_baseline: string | number | null
  deviation_score: string | number | null
  is_censored_context: boolean
  details: Record<string, unknown>
  applied_thresholds_snapshot: Record<string, unknown> | null
  action_source: string
  detected_at: string
}

export interface PaginatedAnomalyResponse {
  items: AnomalyEventItem[]
  total: number
  limit: number
  offset: number
  severity_counts: Record<string, number>
  type_counts: Record<string, number>
}

export interface AnomalyFilterParams {
  anomaly_type?: AnomalyType
  detection_method?: DetectionMethod
  severity?: AnomalySeverity
  product_id?: number
  start_date?: string
  end_date?: string
  limit?: number
  offset?: number
}

export interface AnomalyScanRequest {
  scan_date?: string
  emit_alerts?: boolean
}

export interface AnomalyScanResponse {
  scan_date: string
  detected_count: number
  created_count: number
  deduplicated_count: number
  alerts_created_count: number
  alerts_suppressed_count: number
  applied_config: AnomalyConfig
  events: AnomalyEventItem[]
}
