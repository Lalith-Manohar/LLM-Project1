export type ReportType =
  | 'sales'
  | 'inventory'
  | 'movements'
  | 'procurement'
  | 'forecasts'
  | 'returns'
  | 'finance'
  | 'shipping'
  | 'audit'

export type ExportFormat = 'csv' | 'json'

export interface ReportFilterParams {
  report_type: ReportType
  start_date?: string
  end_date?: string
  source_origin?: string
  status?: string
  stock_code?: string
  limit?: number
  offset?: number
}

export interface ReportPreviewResponse {
  report_type: ReportType
  columns: string[]
  items: Record<string, unknown>[]
  total: number
  limit: number
  offset: number
}
