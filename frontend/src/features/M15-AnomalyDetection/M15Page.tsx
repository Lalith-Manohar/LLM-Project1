import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Info,
  RefreshCw,
  RotateCcw,
  Settings,
  ShieldAlert,
} from 'lucide-react'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ApiError } from '@/services/api/client'
import { m15Api } from '@/services/m15Api'
import type {
  AnomalyConfig,
  AnomalyFilterParams,
  AnomalyScanResponse,
  AnomalySeverity,
  AnomalyType,
  PaginatedAnomalyResponse,
} from '@/types/m15'

const PAGE_SIZE = 10

const ANOMALY_TYPES: AnomalyType[] = [
  'demand_spike',
  'demand_drop',
  'return_surge',
  'cancellation_surge',
  'rapid_depletion',
  'inventory_integrity',
  'procurement_variance',
]

const SEVERITIES: AnomalySeverity[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

const SYSTEM_DEFAULTS: AnomalyConfig = {
  anomaly_rolling_window_days: 30,
  anomaly_min_sample_days: 5,
  anomaly_z_threshold: '2.50',
  anomaly_price_variance_pct: '20.00',
  anomaly_return_surge_ratio: '2.00',
  anomaly_cancel_surge_ratio: '2.00',
  anomaly_depletion_ratio: '0.75',
}

const SEVERITY_BADGE: Record<AnomalySeverity, string> = {
  CRITICAL: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/60',
  HIGH: 'bg-orange-100 text-orange-800 border-orange-200 dark:bg-orange-950/60 dark:text-orange-300 dark:border-orange-800/60',
  MEDIUM: 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/60',
  LOW: 'bg-zinc-100 text-zinc-700 border-zinc-200 dark:bg-[#1b1d22] dark:text-zinc-300 dark:border-[#2c2f38]',
}

// M15 Anomaly Detection: displays anomaly KPIs, severity breakdowns, expandable event
// history, and Store Manager-only threshold configuration & manual scan controls.
export function M15Page() {
  const { activeWorkspace } = useWorkspace()
  const isStoreManager = activeWorkspace === 'store_manager'

  const [anomalyType, setAnomalyType] = useState<string>('')
  const [severity, setSeverity] = useState<string>('')
  const [productIdInput, setProductIdInput] = useState<string>('')
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [page, setPage] = useState<number>(0)

  const [history, setHistory] = useState<PaginatedAnomalyResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({})

  const [scanning, setScanning] = useState<boolean>(false)
  const [scanResult, setScanResult] = useState<AnomalyScanResponse | null>(null)
  const [scanError, setScanError] = useState<string | null>(null)

  const [config, setConfig] = useState<AnomalyConfig | null>(null)
  const [draftConfig, setDraftConfig] = useState<AnomalyConfig>(SYSTEM_DEFAULTS)
  const [configSaving, setConfigSaving] = useState<boolean>(false)
  const [configError, setConfigError] = useState<string | null>(null)
  const [configSuccess, setConfigSuccess] = useState<string | null>(null)
  const [confirmReset, setConfirmReset] = useState<boolean>(false)

  const filterValidationError = useMemo(() => {
    if (startDate && endDate && startDate > endDate) {
      return 'Start date cannot be greater than end date.'
    }
    if (productIdInput.trim() !== '') {
      const parsed = Number(productIdInput.trim())
      if (!Number.isInteger(parsed) || parsed < 1) {
        return 'Product ID must be a positive integer.'
      }
    }
    return null
  }, [startDate, endDate, productIdInput])

  const queryParams: AnomalyFilterParams = useMemo(
    () => ({
      anomaly_type: (anomalyType || undefined) as AnomalyType | undefined,
      severity: (severity || undefined) as AnomalySeverity | undefined,
      product_id: productIdInput.trim() ? Number(productIdInput.trim()) : undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [anomalyType, severity, productIdInput, startDate, endDate, page],
  )

  const loadHistory = useCallback(
    async (signal?: AbortSignal) => {
      if (filterValidationError) {
        setError(filterValidationError)
        setLoading(false)
        return
      }
      setLoading(true)
      setError(null)
      try {
        const res = await m15Api.listAnomalies(queryParams, signal)
        setHistory(res)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Failed to load anomaly history.')
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [queryParams, filterValidationError],
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadHistory(controller.signal)
    return () => controller.abort()
  }, [loadHistory])

  useEffect(() => {
    if (!isStoreManager) return
    const controller = new AbortController()
    m15Api
      .getConfig(controller.signal)
      .then((cfg) => {
        setConfig(cfg)
        setDraftConfig(cfg)
      })
      .catch((err) => {
        if ((err as Error).name === 'AbortError') return
        setConfigError(err instanceof ApiError ? err.message : 'Failed to load configuration.')
      })
    return () => controller.abort()
  }, [isStoreManager])

  const handleRunScan = async () => {
    setScanning(true)
    setScanError(null)
    try {
      const res = await m15Api.runScan({ emit_alerts: true }, activeWorkspace)
      setScanResult(res)
      setPage(0)
      await loadHistory()
    } catch (err) {
      setScanError(err instanceof ApiError ? err.message : 'Anomaly scan failed.')
    } finally {
      setScanning(false)
    }
  }

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault()
    setConfigSaving(true)
    setConfigError(null)
    setConfigSuccess(null)
    try {
      const updated = await m15Api.updateConfig(draftConfig, activeWorkspace)
      setConfig(updated)
      setDraftConfig(updated)
      setConfigSuccess('Configuration saved (applies forward-only to future scans).')
    } catch (err) {
      setConfigError(err instanceof ApiError ? err.message : 'Failed to save configuration.')
    } finally {
      setConfigSaving(false)
    }
  }

  const handleResetConfig = async () => {
    setConfigSaving(true)
    setConfigError(null)
    setConfigSuccess(null)
    try {
      const reset = await m15Api.resetConfig(activeWorkspace)
      setConfig(reset)
      setDraftConfig(reset)
      setConfirmReset(false)
      setConfigSuccess('Configuration reset to system defaults.')
    } catch (err) {
      setConfigError(err instanceof ApiError ? err.message : 'Failed to reset configuration.')
    } finally {
      setConfigSaving(false)
    }
  }

  const totalPages = history ? Math.max(1, Math.ceil(history.total / PAGE_SIZE)) : 1
  const sevCounts = history?.severity_counts ?? {}
  const typeCounts = history?.type_counts ?? {}
  const maxTypeCount = Math.max(1, ...Object.values(typeCounts))

  return (
    <div className="space-y-6 p-6">
      {/* Header & Manual Scan */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">M15 — Anomaly Detection</h1>
          <p className="text-sm text-slate-600">
            Hybrid deterministic and statistical anomaly detection across demand, returns,
            cancellations, inventory, and procurement.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleRunScan()}
          disabled={scanning}
          className="inline-flex items-center gap-2 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${scanning ? 'animate-spin' : ''}`} />
          {scanning ? 'Running Scan...' : 'Run Anomaly Scan'}
        </button>
      </div>

      {/* Observational Boundary Banner */}
      <div
        role="note"
        className="flex items-start gap-2.5 rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-700" />
        <span>
          Observational Intelligence Only: M15 records immutable anomaly evidence and routes
          duplicate-suppressed alerts without modifying inventory, orders, prices, or POs.
        </span>
      </div>

      {/* Scan Result / Error Feedback */}
      {scanError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{scanError}</span>
        </div>
      )}

      {scanResult && (
        <div
          data-testid="m15-scan-summary"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900"
        >
          <span className="font-semibold">Scan Completed ({scanResult.scan_date}): </span>
          Detected {scanResult.detected_count} · Created {scanResult.created_count} · Deduplicated{' '}
          {scanResult.deduplicated_count} · Alerts Created {scanResult.alerts_created_count} · Alerts
          Suppressed {scanResult.alerts_suppressed_count}
        </div>
      )}

      {/* Overview KPIs */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Total Anomalies</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{history?.total ?? 0}</p>
        </div>
        {SEVERITIES.map((sev) => (
          <div key={sev} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">{sev}</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{sevCounts[sev] ?? 0}</p>
          </div>
        ))}
      </div>

      {/* Type Distribution */}
      {Object.keys(typeCounts).length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Activity className="h-4 w-4 text-indigo-600" />
            Anomaly Distribution by Category
          </h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {Object.entries(typeCounts).map(([t, cnt]) => (
              <div key={t} className="text-xs">
                <div className="mb-0.5 flex justify-between text-slate-700">
                  <span className="font-mono">{t}</span>
                  <span className="font-semibold">{cnt}</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded bg-slate-100">
                  <div
                    className="h-full bg-indigo-500"
                    style={{ width: `${(cnt / maxTypeCount) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div>
            <label htmlFor="m15-type" className="block text-xs font-medium text-slate-700">
              Anomaly Type
            </label>
            <select
              id="m15-type"
              aria-label="Anomaly Type"
              value={anomalyType}
              onChange={(e) => {
                setAnomalyType(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="">All Types</option>
              {ANOMALY_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="m15-severity" className="block text-xs font-medium text-slate-700">
              Severity
            </label>
            <select
              id="m15-severity"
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
            <label htmlFor="m15-product-id" className="block text-xs font-medium text-slate-700">
              Product ID
            </label>
            <input
              id="m15-product-id"
              aria-label="Product ID"
              type="text"
              placeholder="e.g. 12"
              value={productIdInput}
              onChange={(e) => {
                setProductIdInput(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m15-start-date" className="block text-xs font-medium text-slate-700">
              Start Date
            </label>
            <input
              id="m15-start-date"
              aria-label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m15-end-date" className="block text-xs font-medium text-slate-700">
              End Date
            </label>
            <input
              id="m15-end-date"
              aria-label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => {
                setEndDate(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={() => {
                setAnomalyType('')
                setSeverity('')
                setProductIdInput('')
                setStartDate('')
                setEndDate('')
                setPage(0)
              }}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset Filters
            </button>
          </div>
        </div>
      </div>

      {/* Loading & Error */}
      {loading && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600"
        >
          <RefreshCw className="h-4 w-4 animate-spin text-indigo-600" />
          Loading anomaly history...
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

      {/* Anomaly History Table */}
      {!loading && !error && history && (
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ShieldAlert className="h-4 w-4 text-indigo-600" />
            Immutable Anomaly History
          </h2>

          {history.items.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-8 text-center text-sm text-slate-600">
              No anomaly events match the current filters.
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Product / Scope</th>
                      <th className="px-3 py-2">Type</th>
                      <th className="px-3 py-2">Severity</th>
                      <th className="px-3 py-2 text-right">Observed</th>
                      <th className="px-3 py-2 text-right">Baseline</th>
                      <th className="px-3 py-2 text-right">Score</th>
                      <th className="px-3 py-2">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {history.items.map((ev) => {
                      const isExpanded = !!expandedIds[ev.id]
                      return (
                        <tr key={ev.id}>
                          <td className="px-3 py-2 whitespace-nowrap">{ev.detection_date}</td>
                          <td className="px-3 py-2">
                            {ev.stock_code ? (
                              <span className="font-mono font-medium">{ev.stock_code}</span>
                            ) : (
                              <span className="text-slate-500">Store-Wide</span>
                            )}
                          </td>
                          <td className="px-3 py-2 font-mono">{ev.anomaly_type}</td>
                          <td className="px-3 py-2">
                            <span
                              className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-semibold ${SEVERITY_BADGE[ev.severity]}`}
                            >
                              {ev.severity}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-right font-mono">{ev.observed_value}</td>
                          <td className="px-3 py-2 text-right font-mono">
                            {ev.expected_baseline ?? '—'}
                          </td>
                          <td className="px-3 py-2 text-right font-mono">
                            {ev.deviation_score ?? '—'}
                          </td>
                          <td className="px-3 py-2">
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedIds((prev) => ({ ...prev, [ev.id]: !prev[ev.id] }))
                              }
                              className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
                            >
                              {isExpanded ? (
                                <ChevronDown className="h-3.5 w-3.5" />
                              ) : (
                                <ChevronRight className="h-3.5 w-3.5" />
                              )}
                              {isExpanded ? 'Hide' : 'View'}
                            </button>
                            {isExpanded && (
                              <pre className="mt-1 max-w-xs overflow-x-auto rounded bg-slate-50 p-2 text-[11px] text-slate-700">
                                {JSON.stringify(ev.details, null, 2)}
                              </pre>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              <div className="mt-4 flex items-center justify-between text-xs text-slate-600">
                <span>
                  Page {page + 1} of {totalPages} ({history.total} total)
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
        </div>
      )}

      {/* Store Manager Bounded Configuration Panel */}
      {isStoreManager ? (
        <form
          onSubmit={(e) => void handleSaveConfig(e)}
          className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
        >
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Settings className="h-4 w-4 text-indigo-600" />
              Bounded Detection Configuration (Store Manager Only)
            </h2>
            {!confirmReset ? (
              <button
                type="button"
                onClick={() => setConfirmReset(true)}
                className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset to Defaults
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <span className="text-xs text-amber-800">Confirm reset?</span>
                <button
                  type="button"
                  disabled={configSaving}
                  onClick={() => void handleResetConfig()}
                  className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-700"
                >
                  Confirm Reset
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmReset(false)}
                  className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>

          {configError && (
            <div role="alert" className="mb-3 rounded bg-red-50 p-2.5 text-xs text-red-800">
              {configError}
            </div>
          )}
          {configSuccess && (
            <div role="status" className="mb-3 rounded bg-emerald-50 p-2.5 text-xs text-emerald-800">
              {configSuccess}
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <div>
              <label htmlFor="cfg-window" className="block font-medium text-slate-700">
                Rolling Window Days (Default: {SYSTEM_DEFAULTS.anomaly_rolling_window_days})
              </label>
              <input
                id="cfg-window"
                aria-label="Rolling Window Days"
                type="number"
                value={draftConfig.anomaly_rolling_window_days}
                onChange={(e) =>
                  setDraftConfig((c) => ({
                    ...c,
                    anomaly_rolling_window_days: Number(e.target.value),
                  }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
              />
              {config && (
                <span className="text-[11px] text-slate-500">
                  Saved: {config.anomaly_rolling_window_days}
                </span>
              )}
            </div>

            <div>
              <label htmlFor="cfg-z" className="block font-medium text-slate-700">
                Z-Score Threshold (Default: {SYSTEM_DEFAULTS.anomaly_z_threshold})
              </label>
              <input
                id="cfg-z"
                aria-label="Z-Score Threshold"
                type="text"
                value={draftConfig.anomaly_z_threshold}
                onChange={(e) =>
                  setDraftConfig((c) => ({ ...c, anomaly_z_threshold: e.target.value }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
              />
              {config && (
                <span className="text-[11px] text-slate-500">
                  Saved: {config.anomaly_z_threshold}
                </span>
              )}
            </div>

            <div>
              <label htmlFor="cfg-price-var" className="block font-medium text-slate-700">
                Price Variance % (Default: {SYSTEM_DEFAULTS.anomaly_price_variance_pct})
              </label>
              <input
                id="cfg-price-var"
                aria-label="Price Variance %"
                type="text"
                value={draftConfig.anomaly_price_variance_pct}
                onChange={(e) =>
                  setDraftConfig((c) => ({ ...c, anomaly_price_variance_pct: e.target.value }))
                }
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
              />
              {config && (
                <span className="text-[11px] text-slate-500">
                  Saved: {config.anomaly_price_variance_pct}
                </span>
              )}
            </div>

            <div className="flex items-end">
              <button
                type="submit"
                disabled={configSaving}
                className="w-full rounded-md bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {configSaving ? 'Saving...' : 'Save Configuration'}
              </button>
            </div>
          </div>
        </form>
      ) : (
        <div
          data-testid="m15-config-restricted"
          className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600"
        >
          Anomaly threshold configuration is restricted to the Store Manager (Admin) workspace.
        </div>
      )}
    </div>
  )
}
