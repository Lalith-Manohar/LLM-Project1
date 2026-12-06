export type AlertSourceModule =
  | 'inventory_control'
  | 'predictive_planner'
  | 'anomaly_detection'
  | 'lifecycle_intelligence'
  | 'procurement'
  | 'demand_forecasting'
  | 'system'

export type AlertSeverity = 'INFO' | 'WARNING' | 'ELEVATED' | 'CRITICAL'
export type AlertStatus = 'active' | 'acknowledged' | 'resolved'

export interface AlertItem {
  id: number
  product_id: number | null
  stock_code: string | null
  description: string | null
  anomaly_event_id: number | null
  purchase_order_id: number | null
  source_module: AlertSourceModule
  alert_type: string
  severity: AlertSeverity
  dedup_key: string | null
  title: string
  message: string
  alert_status: AlertStatus
  created_source: string
  acknowledged_workspace: string | null
  acknowledged_operator_ref: string | null
  resolved_workspace: string | null
  resolved_operator_ref: string | null
  acknowledged_at: string | null
  resolved_at: string | null
  created_at: string
}

export interface PaginatedAlertResponse {
  items: AlertItem[]
  total: number
  active_count: number
  limit: number
  offset: number
  severity_counts: Record<string, number>
}

export interface AlertFilterParams {
  alert_status?: AlertStatus
  severity?: AlertSeverity
  source_module?: AlertSourceModule
  product_id?: number
  limit?: number
  offset?: number
}
