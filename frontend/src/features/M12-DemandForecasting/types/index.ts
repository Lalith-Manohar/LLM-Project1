export type SupportedHorizon = 7 | 15 | 30 | 90

export interface HorizonPredictionDetail {
  horizon_days: number
  predicted_demand: number
  model_name: string
}

export interface PersistedForecastEntry {
  id: number
  product_id: number
  model_run_id: number
  forecast_date: string
  horizon_days: number
  predicted_quantity: number
  status_flag: string
  selected_workspace: string | null
  action_source: string
  created_at: string
}

export interface SkuForecastLookupResponse {
  sku_id: string
  product_id: number | null
  stock_code: string
  description: string | null
  is_uci_baseline: boolean
  horizons: number[]
  predictions: Record<string, number>
  forecast_details: HorizonPredictionDetail[]
  model_version: string
  model_generation: string
  source: 'ml_historical' | 'persisted_mysql' | 'operational_fallback'
  persisted_to_db: boolean
  persisted_runs: PersistedForecastEntry[]
  generated_at: string
}

export interface CatalogSkuOption {
  stock_code: string
  product_id: number | null
  description: string
  is_uci_baseline: boolean
  is_active: boolean
  source: 'm01_catalog' | 'uci_preset'
}

export interface CatalogSkuListResponse {
  items: CatalogSkuOption[]
  total: number
  metadata: Record<string, unknown>
}

export interface SupportedHorizonInfo {
  horizon_days: number
  horizon_label: string
  business_use_case: string
}

export interface SupportedHorizonsResponse {
  supported_horizons: number[]
  definitions: SupportedHorizonInfo[]
}

export interface ModelHorizonMetrics {
  horizon_days?: number
  horizon_label?: string
  model_name?: string
  mae?: number
  rmse?: number
  wape?: number
  [key: string]: unknown
}

export interface ModelMetricsResponse {
  version?: string
  best_model_family?: string
  horizons?: Record<string, ModelHorizonMetrics>
  [key: string]: unknown
}

export interface ModelInfoResponse {
  version?: string
  best_model_family?: string
  feature_columns?: string[]
  horizons?: Record<string, unknown>
  [key: string]: unknown
}
