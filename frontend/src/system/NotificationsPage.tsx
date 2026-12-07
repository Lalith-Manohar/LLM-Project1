// SYS-03 Smart Alerts: lists actionable operational alerts by severity and module and
// notifies the topbar bell badge when alerts are acknowledged or resolved.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Bell, Check, CheckCheck, RefreshCw } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ApiError } from '@/services/api/client'
import { alertsApi } from '@/services/alertsApi'
import type {
  AlertFilterParams,
  AlertSeverity,
  AlertSourceModule,
  AlertStatus,
  PaginatedAlertResponse,
} from '@/types/sys03'

const PAGE_SIZE = 10

const SEVERITIES: AlertSeverity[] = ['CRITICAL', 'ELEVATED', 'WARNING', 'INFO']
const STATUSES: AlertStatus[] = ['active', 'acknowledged', 'resolved']
const SOURCE_MODULES: AlertSourceModule[] = [
  'inventory_control',
  'predictive_planner',
  'anomaly_detection',
  'lifecycle_intelligence',
  'procurement',
  'demand_forecasting',
  'system',
]

const SEVERITY_BADGE: Record<AlertSeverity, string> = {
  CRITICAL: 'bg-red-100 text-red-800 border-red-200',
  ELEVATED: 'bg-orange-100 text-orange-800 border-orange-200',
  WARNING: 'bg-amber-100 text-amber-800 border-amber-200',
  INFO: 'bg-blue-100 text-blue-800 border-blue-200',
}

const STATUS_BADGE: Record<AlertStatus, string> = {
  active: 'bg-red-50 text-red-700 border-red-200',
  acknowledged: 'bg-amber-50 text-amber-700 border-amber-200',
  resolved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
}

export function NotificationsPage() {
  const { activeWorkspace } = useWorkspace()

  const [alertStatus, setAlertStatus] = useState<string>('')
  const [severity, setSeverity] = useState<string>('')
  const [sourceModule, setSourceModule] = useState<string>('')
  const [productIdInput, setProductIdInput] = useState<string>('')
  const [page, setPage] = useState<number>(0)

  const [data, setData] = useState<PaginatedAlertResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [mutatingId, setMutatingId] = useState<number | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const productValidationError = useMemo(() => {
    if (productIdInput.trim() === '') return null
    const parsed = Number(productIdInput.trim())
    if (!Number.isInteger(parsed) || parsed < 1) {
      return 'Product ID must be a positive integer.'
    }
    return null
  }, [productIdInput])

  const queryParams: AlertFilterParams = useMemo(
    () => ({
      alert_status: (alertStatus || undefined) as AlertStatus | undefined,
      severity: (severity || undefined) as AlertSeverity | undefined,
      source_module: (sourceModule || undefined) as AlertSourceModule | undefined,
      product_id: productIdInput.trim() ? Number(productIdInput.trim()) : undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [alertStatus, severity, sourceModule, productIdInput, page],
  )

  const loadAlerts = useCallback(
    async (signal?: AbortSignal) => {
      if (productValidationError) {
        setError(productValidationError)
        setLoading(false)
        return
      }
      setLoading(true)
      setError(null)
      try {
        const res = await alertsApi.listAlerts(queryParams, activeWorkspace, signal)
        setData(res)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Failed to load alerts.')
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [queryParams, activeWorkspace, productValidationError],
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadAlerts(controller.signal)
    return () => controller.abort()
  }, [loadAlerts])

  const handleAcknowledge = async (alertId: number) => {
    setMutatingId(alertId)
    setError(null)
    setFeedback(null)
    try {
      await alertsApi.acknowledgeAlert(alertId, activeWorkspace)
      setFeedback(`Alert #${alertId} acknowledged.`)
      window.dispatchEvent(new Event('nexora-alerts-updated'))
      await loadAlerts()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to acknowledge alert.')
    } finally {
      setMutatingId(null)
    }
  }

  const handleResolve = async (alertId: number) => {
    setMutatingId(alertId)
    setError(null)
    setFeedback(null)
    try {
      await alertsApi.resolveAlert(alertId, activeWorkspace)
      setFeedback(`Alert #${alertId} resolved.`)
      window.dispatchEvent(new Event('nexora-alerts-updated'))
      await loadAlerts()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to resolve alert.')
    } finally {
      setMutatingId(null)
    }
  }

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  const sevCounts = data?.severity_counts ?? {}

  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-03 — Smart Alerts & Notifications"
        description="Actionable deduplicated operational notifications across modules."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'Notifications' },
        ]}
        actions={
          <StatusBadge variant={data && data.active_count > 0 ? 'warning' : 'success'}>
            {data ? `${data.active_count} Active` : 'Smart Alerts'}
          </StatusBadge>
        }
      />

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-6">
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Total Matching</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{data?.total ?? 0}</p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Active Alerts</p>
          <p className="mt-1 text-2xl font-bold text-red-700">{data?.active_count ?? 0}</p>
        </div>
        {SEVERITIES.map((sev) => (
          <div key={sev} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">{sev}</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{sevCounts[sev] ?? 0}</p>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label htmlFor="sys03-status" className="block text-xs font-medium text-slate-700">
              Status
            </label>
            <select
              id="sys03-status"
              aria-label="Status"
              value={alertStatus}
              onChange={(e) => {
                setAlertStatus(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="">All Statuses</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="sys03-severity" className="block text-xs font-medium text-slate-700">
              Severity
            </label>
            <select
              id="sys03-severity"
              aria-label="Severity"
              value={severity}
              onChange={(e) => {
                setSeverity(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="">All Severities</option>
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="sys03-source" className="block text-xs font-medium text-slate-700">
              Source Module
            </label>
            <select
              id="sys03-source"
              aria-label="Source Module"
              value={sourceModule}
              onChange={(e) => {
                setSourceModule(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="">All Sources</option>
              {SOURCE_MODULES.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="sys03-product-id" className="block text-xs font-medium text-slate-700">
              Product ID
            </label>
            <input
              id="sys03-product-id"
              aria-label="Product ID"
              type="text"
              placeholder="e.g. 10"
              value={productIdInput}
              onChange={(e) => {
                setProductIdInput(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={() => {
                setAlertStatus('')
                setSeverity('')
                setSourceModule('')
                setProductIdInput('')
                setPage(0)
              }}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset Filters
            </button>
          </div>
        </div>
      </div>

      {/* Feedback, Loading & Error */}
      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900"
        >
          {feedback}
        </div>
      )}

      {loading && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600"
        >
          <RefreshCw className="h-4 w-4 animate-spin text-indigo-600" />
          Loading alerts...
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Alerts List */}
      {!loading && data && (
        <Card>
          <CardContent>
            {data.items.length === 0 ? (
              <EmptyState
                icon={<Bell className="h-5 w-5" />}
                title="No notifications"
                description="No workspace alerts match the current filters."
              />
            ) : (
              <>
                <div className="divide-y divide-slate-200">
                  {data.items.map((alert) => (
                    <div
                      key={alert.id}
                      className="flex flex-col gap-3 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-semibold ${SEVERITY_BADGE[alert.severity]}`}
                          >
                            {alert.severity}
                          </span>
                          <span
                            className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-medium ${STATUS_BADGE[alert.alert_status]}`}
                          >
                            {alert.alert_status}
                          </span>
                          <span className="font-mono text-xs text-slate-500">
                            {alert.source_module}
                          </span>
                          {alert.stock_code && (
                            <span className="font-mono text-xs font-medium text-slate-700">
                              SKU: {alert.stock_code}
                            </span>
                          )}
                        </div>
                        <p className="text-sm font-semibold text-slate-900">{alert.title}</p>
                        <p className="text-xs text-slate-600">{alert.message}</p>
                        <p className="text-[11px] text-slate-400">
                          Created: {alert.created_at}
                          {alert.acknowledged_at && ` · Acknowledged: ${alert.acknowledged_at}`}
                          {alert.resolved_at && ` · Resolved: ${alert.resolved_at}`}
                        </p>
                      </div>

                      <div className="flex shrink-0 items-center gap-2">
                        {alert.alert_status === 'active' && (
                          <button
                            type="button"
                            disabled={mutatingId === alert.id}
                            onClick={() => void handleAcknowledge(alert.id)}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                          >
                            <Check className="h-3.5 w-3.5" />
                            Acknowledge
                          </button>
                        )}
                        {alert.alert_status !== 'resolved' && (
                          <button
                            type="button"
                            disabled={mutatingId === alert.id}
                            onClick={() => void handleResolve(alert.id)}
                            className="inline-flex items-center gap-1 rounded bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                          >
                            <CheckCheck className="h-3.5 w-3.5" />
                            Resolve
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {/* Pagination */}
                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
                  <span>
                    Page {page + 1} of {totalPages} ({data.total} total)
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page === 0}
                      onClick={() => setPage((p) => Math.max(0, p - 1))}
                      className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={page + 1 >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                      className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
