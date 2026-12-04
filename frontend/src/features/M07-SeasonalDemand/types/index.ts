export type SourceOriginFilter = 'uci_historical' | 'operational' | 'all'
export type SingleSourceOrigin = 'uci_historical' | 'operational'
export type CurrencyCode = 'GBP' | 'INR'

export interface DataSpanMetadata {
  start_date: string | null
  end_date: string | null
  record_count: number
  has_data: boolean
  empty_state_reason: string | null
}

export interface CoverageWarning {
  is_sparse: boolean
  observed_days: number
  span_days: number
  warning_message: string | null
}

export interface WeekdayDemandPoint {
  weekday_index: number
  weekday_name: string
  gross_units: string
  gross_revenue: string
  calendar_day_count: number
  zero_demand_days: number
  average_daily_units: string
  average_daily_revenue: string
  share_pct: string | null
}

export interface SourceDayOfWeekBlock {
  source_origin: SingleSourceOrigin
  currency: CurrencyCode
  label: string
  data_span: DataSpanMetadata
  total_gross_units: string
  total_gross_revenue: string
  coverage: CoverageWarning
  weekdays: WeekdayDemandPoint[]
}

export interface SeasonalityDayOfWeekResponse {
  disclaimer: string
  sources: SourceDayOfWeekBlock[]
}

export interface HeatmapCell {
  month: number
  month_name: string
  weekday_index: number
  weekday_name: string
  gross_units: string
  gross_revenue: string
  calendar_day_count: number
  average_daily_units: string
  is_partial_month: boolean
}

export interface SourceHeatmapBlock {
  source_origin: SingleSourceOrigin
  currency: CurrencyCode
  label: string
  data_span: DataSpanMetadata
  total_gross_units: string
  total_gross_revenue: string
  partial_months: number[]
  cells: HeatmapCell[]
}

export interface SeasonalityHeatmapResponse {
  disclaimer: string
  sources: SourceHeatmapBlock[]
}

export interface MonthlyDemandPoint {
  month: number
  month_name: string
  gross_units: string
  gross_revenue: string
  calendar_day_count: number
  average_daily_units: string
  seasonal_index: string | null
  is_surge: boolean
  is_partial_month: boolean
}

export interface YearlyOverlayPoint {
  month: number
  month_name: string
  gross_units: string | null
  gross_revenue: string | null
  average_daily_units: string | null
  calendar_day_count: number
  is_available: boolean
  is_partial_month: boolean
}

export interface YearlyOverlaySeries {
  year: number
  points: YearlyOverlayPoint[]
}

export interface SourceMonthlyBlock {
  source_origin: SingleSourceOrigin
  currency: CurrencyCode
  label: string
  data_span: DataSpanMetadata
  surge_threshold: string
  overall_daily_average: string
  coverage: CoverageWarning
  months: MonthlyDemandPoint[]
  yearly_overlays: YearlyOverlaySeries[]
}

export interface SeasonalityMonthlyResponse {
  disclaimer: string
  sources: SourceMonthlyBlock[]
}

export interface PeriodWindowSummary {
  start_date: string
  end_date: string
  calendar_days: number
  gross_units: string
  gross_revenue: string
  average_daily_units: string
}

export interface SourceCompareBlock {
  source_origin: SingleSourceOrigin
  currency: CurrencyCode
  label: string
  period_a: PeriodWindowSummary
  period_b: PeriodWindowSummary
  units_delta: string
  units_delta_pct: string | null
  revenue_delta: string
  revenue_delta_pct: string | null
  daily_velocity_delta: string
  daily_velocity_delta_pct: string | null
}

export interface SeasonalityCompareResponse {
  disclaimer: string
  sources: SourceCompareBlock[]
}

export interface SeasonalityFilterParams {
  source_origin: SourceOriginFilter
  start_date?: string
  end_date?: string
  stock_code?: string
  category_id?: number
  surge_threshold?: string
}

export interface SeasonalityCompareParams {
  period_a_start: string
  period_a_end: string
  period_b_start: string
  period_b_end: string
  source_origin: SourceOriginFilter
  stock_code?: string
  category_id?: number
}
