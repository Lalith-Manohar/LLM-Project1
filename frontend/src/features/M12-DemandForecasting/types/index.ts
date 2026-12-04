export type SupportedHorizon = 7 | 15 | 30 | 90

export interface HorizonPredictionDetail {
  horizon_days: number
  predicted_demand: number
  model_name: string
  wape?: number | null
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
  supported_horizons_days: number[]
  description: string
  horizon_definitions: Record<string, string>
  supported_horizons?: number[]
  definitions?: SupportedHorizonInfo[]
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

export interface ModelBestMetrics {
  model_name?: string
  algorithm?: string
  mae?: number
  rmse?: number
  wape?: number
  [key: string]: unknown
}

export interface ModelHorizonEntry {
  horizon_days?: number
  selected_model?: string
  model_file?: string
  best_metrics?: ModelBestMetrics
  [key: string]: unknown
}

export interface ModelMetricsResponse {
  project?: string
  milestone?: string
  dataset_reference?: string
  training_timestamp?: string
  encoding_strategy?: string
  backtesting_strategy?: string
  models?: Record<string, ModelHorizonEntry>
  version?: string
  best_model_family?: string
  horizons?: Record<string, ModelHorizonMetrics>
  [key: string]: unknown
}

export interface ModelInfoResponse {
  project?: string
  version?: string
  status?: string
  python_version?: string
  scikit_learn_version?: string
  supported_horizons?: number[]
  active_models?: Record<string, string>
  best_model_family?: string
  feature_columns?: string[]
  categorical_columns?: string[]
  numerical_columns?: string[]
  unseen_sku_handling?: string
  horizons?: Record<string, unknown>
  [key: string]: unknown
}

export interface HistoricalFeaturesInput {
  day_of_week?: number
  month?: number
  day_of_month?: number
  lag_1: number
  lag_7: number
  lag_14: number
  lag_28: number
  rolling_mean_7: number
  rolling_mean_28: number
}

export interface ForecastRequestPayload {
  stock_code: string
  horizons?: number[]
  features?: HistoricalFeaturesInput
}

export interface ForecastApiResponse {
  stock_code: string
  horizons: number[]
  predictions: Record<string, number>
  horizon_details: HorizonPredictionDetail[]
  units: string
  model_version: string
  timestamp: string
  warnings: string[]
  observation_date?: string | null
  history_days?: number | null
  is_auto_generated: boolean
  status: string
  total_predicted_demand?: number | null
  horizon_days?: number | null
}
