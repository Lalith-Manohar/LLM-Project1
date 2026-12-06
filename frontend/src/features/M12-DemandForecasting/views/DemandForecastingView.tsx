import {
  Activity,
  AlertTriangle,
  Database,
  History,
  Layers,
  LineChart,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { useOptionalEntityContext } from '@/utils/contextualNavigation'
import { ForecastHorizonChart } from '../components/ForecastHorizonChart'
import { ModelMetricsPanel } from '../components/ModelMetricsPanel'
import { useDemandForecast } from '../hooks/useDemandForecast'
import type { SupportedHorizon } from '../types'

const ALL_HORIZONS: SupportedHorizon[] = [7, 15, 30, 90]

function getDriftBadgeClass(status: string): string {
  switch (status) {
    case 'healthy':
      return 'border-emerald-200 bg-emerald-50 text-emerald-800'
    case 'warning':
      return 'border-amber-200 bg-amber-50 text-amber-900'
    case 'drift_detected':
      return 'border-red-200 bg-red-50 text-red-800'
    case 'not_evaluated':
    default:
      return 'border-slate-300 bg-slate-100 text-slate-700'
  }
}

function getDriftExplanation(status: string): string {
  switch (status) {
    case 'healthy':
      return 'Operational demand error is within normal threshold.'
    case 'warning':
      return 'Moderate forecast deviation observed; monitor upcoming B2B orders.'
    case 'drift_detected':
      return 'Significant forecast drift detected; schedule offline CLI retraining.'
    case 'not_evaluated':
    default:
      return 'Insufficient operational observations (< 5 matched days) to evaluate drift.'
  }
}

function formatPayloadUomQty(payload: Record<string, unknown>): string {
  const qty = payload.quantity ?? payload.ordered_quantity ?? payload.qty
  const uom = payload.uom ?? payload.order_uom ?? payload.unit
  const qtyText = qty !== undefined && qty !== null ? String(qty) : '—'
  const uomText = uom !== undefined && uom !== null && String(uom).trim() ? String(uom) : '—'
  return `${qtyText} (${uomText})`
}

export function DemandForecastingView() {
  const { activeWorkspace } = useWorkspace()
  const entityCtx = useOptionalEntityContext()
  const contextSku =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku ? entityCtx.sku : ''
  const {
    searchQuery,
    setSearchQuery,
    catalogSkus,
    selectedSku,
    setSelectedSku,
    selectedHorizons,
    toggleHorizon,
    inferenceMode,
    setInferenceMode,
    manualFeatures,
    setManualFeatures,
    persistToDb,
    setPersistToDb,
    forecast,
    horizonsMeta,
    modelMetrics,
    modelInfo,
    loadingForecast,
    loadingCatalog,
    loadingMeta,
    error,
    runForecast,
    b2bStartDate,
    setB2bStartDate,
    b2bEndDate,
    setB2bEndDate,
    aggregatingB2B,
    b2bResult,
    b2bError,
    runB2BAggregation,
    historyProductId,
    setHistoryProductId,
    historyData,
    historyOffset,
    loadingHistory,
    historyError,
    loadForecastHistory,
    quarantineStatusFilter,
    setQuarantineStatusFilter,
    quarantineData,
    quarantineOffset,
    loadingQuarantine,
    quarantineError,
    loadQuarantine,
    driftHorizon,
    setDriftHorizon,
    driftResult,
    runningDriftCheck,
    driftError,
    runDriftCheck,
  } = useDemandForecast(activeWorkspace, contextSku)

  const updateFeature = (field: keyof typeof manualFeatures, raw: string) => {
    const parsed = Math.max(0, Number(raw) || 0)
    setManualFeatures((prev) => ({ ...prev, [field]: parsed }))
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <LineChart className="h-5 w-5 text-indigo-600" />
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              M12 — Demand Forecasting
            </h1>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Multi-horizon unit demand forecasting (7, 15, 30, 90 days) across M01 catalog SKUs and UCI historical baselines.
          </p>
        </div>
        <Badge className="border-slate-200 bg-slate-50 text-slate-700">
          Read-Only ML Inference (y&#770; &ge; 0)
        </Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>SKU &amp; Horizon Forecast Controls</CardTitle>
          <CardDescription>
            Search M01 catalog SKUs or UCI presets, choose horizons, and optionally persist runs to MySQL.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Search Catalog / UCI SKUs
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <Input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter by stock code or description..."
                  className="pl-9"
                />
              </div>
              <div className="max-h-36 overflow-y-auto rounded-md border border-slate-200 bg-white">
                {loadingCatalog ? (
                  <p className="p-2 text-xs text-slate-500">Loading SKUs...</p>
                ) : catalogSkus.length === 0 ? (
                  <p className="p-2 text-xs text-slate-500">
                    No matching catalog SKUs; enter any stock code manually on the right.
                  </p>
                ) : (
                  catalogSkus.map((item) => (
                    <button
                      key={`${item.source}-${item.stock_code}`}
                      type="button"
                      onClick={() => {
                        setSelectedSku(item.stock_code)
                        if (item.product_id != null) {
                          setHistoryProductId(String(item.product_id))
                        }
                      }}
                      className={`flex w-full items-center justify-between border-b border-slate-100 px-3 py-1.5 text-left text-xs last:border-b-0 hover:bg-indigo-50 ${
                        selectedSku === item.stock_code ? 'bg-indigo-50 font-semibold text-indigo-900' : 'text-slate-700'
                      }`}
                    >
                      <span className="truncate">
                        <span className="font-mono">{item.stock_code}</span> — {item.description}
                      </span>
                      <span className="ml-2 shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                        {item.source === 'm01_catalog' ? 'M01' : 'UCI'}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </div>

            <div className="space-y-4">
              <div className="space-y-2">
                <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Selected SKU / Product ID
                </label>
                <Input
                  value={selectedSku}
                  onChange={(e) => setSelectedSku(e.target.value)}
                  placeholder="e.g. 85123A or M01 product ID"
                />
              </div>

              <div className="space-y-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Forecast Horizons (Days)
                </span>
                <div className="flex flex-wrap gap-2">
                  {ALL_HORIZONS.map((h) => {
                    const active = selectedHorizons.includes(h)
                    return (
                      <Button
                        key={h}
                        type="button"
                        size="sm"
                        variant={active ? 'primary' : 'outline'}
                        onClick={() => toggleHorizon(h)}
                      >
                        D_{h} ({h}d)
                      </Button>
                    )
                  })}
                </div>
                {horizonsMeta?.horizon_definitions && (
                  <div className="grid gap-1.5 rounded-md border border-slate-200 bg-slate-50 p-2 text-[11px] text-slate-600">
                    {Object.entries(horizonsMeta.horizon_definitions).map(([key, def]) => (
                      <div key={key}>
                        <span className="font-semibold text-slate-800">{key}:</span> {def}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Inference Mode
                </span>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={inferenceMode === 'auto_post' ? 'primary' : 'outline'}
                    onClick={() => {
                      setInferenceMode('auto_post')
                      setPersistToDb(false)
                    }}
                  >
                    ML Auto-Features (POST /forecast/)
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={inferenceMode === 'predict_manual' ? 'primary' : 'outline'}
                    onClick={() => {
                      setInferenceMode('predict_manual')
                      setPersistToDb(false)
                    }}
                  >
                    Manual Features (POST /predict)
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={inferenceMode === 'catalog_lookup' ? 'primary' : 'outline'}
                    onClick={() => setInferenceMode('catalog_lookup')}
                  >
                    Catalog / MySQL Lookup
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={inferenceMode === 'operational_b2b' ? 'primary' : 'outline'}
                    onClick={() => setInferenceMode('operational_b2b')}
                  >
                    Operational B2B (POST /operational/predict)
                  </Button>
                </div>
              </div>

              {inferenceMode === 'predict_manual' && (
                <div className="grid grid-cols-2 gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3">
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Lag 1d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.lag_1}
                      onChange={(e) => updateFeature('lag_1', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Lag 7d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.lag_7}
                      onChange={(e) => updateFeature('lag_7', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Lag 14d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.lag_14}
                      onChange={(e) => updateFeature('lag_14', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Lag 28d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.lag_28}
                      onChange={(e) => updateFeature('lag_28', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Rolling Mean 7d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.rolling_mean_7}
                      onChange={(e) => updateFeature('rolling_mean_7', e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-medium text-slate-600">Rolling Mean 28d</label>
                    <Input
                      type="number"
                      min={0}
                      step="0.1"
                      value={manualFeatures.rolling_mean_28}
                      onChange={(e) => updateFeature('rolling_mean_28', e.target.value)}
                    />
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                {inferenceMode === 'catalog_lookup' || inferenceMode === 'operational_b2b' ? (
                  <label className="flex items-center gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={persistToDb}
                      onChange={(e) => setPersistToDb(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <Database className="h-3.5 w-3.5 text-slate-500" />
                    Persist run to MySQL (`forecasts`)
                  </label>
                ) : (
                  <span className="text-xs text-slate-500">
                    Read-only inference; no model retraining or stockout math in M12.
                  </span>
                )}

                <Button
                  type="button"
                  onClick={() => void runForecast()}
                  disabled={loadingForecast}
                >
                  <Play className="mr-1.5 h-4 w-4" />
                  {loadingForecast ? 'Forecasting...' : 'Generate Forecast'}
                </Button>
              </div>
            </div>
          </div>

          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </div>
          )}
        </CardContent>
      </Card>

      {forecast && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <Badge
              className={
                forecast.source_kind === 'operational_fallback'
                  ? 'border-amber-200 bg-amber-50 text-amber-900'
                  : forecast.source_kind === 'operational_b2b_ml'
                    ? 'border-indigo-200 bg-indigo-50 text-indigo-800'
                    : 'border-emerald-200 bg-emerald-50 text-emerald-800'
              }
            >
              {forecast.source_label}
            </Badge>
            <Badge className="border-slate-200 bg-slate-50 text-slate-700">
              {forecast.is_uci_baseline ? 'UCI Catalog Baseline' : 'M01 Operational Scope'}
            </Badge>
            <span>Model: {forecast.model_version}</span>
            {forecast.status_flag && (
              <Badge className="border-slate-200 bg-slate-100 text-slate-700">
                Status: {forecast.status_flag}
              </Badge>
            )}
            {forecast.observation_date && (
              <span>Cutoff: {forecast.observation_date}</span>
            )}
            {forecast.history_days !== undefined && forecast.history_days !== null && (
              <span>History: {forecast.history_days} days</span>
            )}
            {forecast.persisted_to_db && (
              <Badge className="border-indigo-200 bg-indigo-50 text-indigo-800">
                Persisted ({forecast.persisted_count} rows)
              </Badge>
            )}
          </div>

          {forecast.warnings.length > 0 && (
            <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              {forecast.warnings.join(' ')}
            </div>
          )}

          <ForecastHorizonChart
            details={forecast.forecast_details}
            stockCode={forecast.stock_code}
          />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-indigo-600" />
              <CardTitle>B2B Confirmed Demand Aggregation &amp; Adjustments</CardTitle>
            </div>
            <CardDescription>
              Aggregates confirmed B2B orders into daily demand observations, isolates bulk/tender spikes, applies server-side demand adjustments, and quarantines malformed rows.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label
                  htmlFor="b2b-start-date"
                  className="text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  Start Date (Optional)
                </label>
                <Input
                  id="b2b-start-date"
                  type="date"
                  value={b2bStartDate}
                  onChange={(e) => setB2bStartDate(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label
                  htmlFor="b2b-end-date"
                  className="text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  End Date (Optional)
                </label>
                <Input
                  id="b2b-end-date"
                  type="date"
                  value={b2bEndDate}
                  onChange={(e) => setB2bEndDate(e.target.value)}
                />
              </div>
            </div>

            <div className="flex items-center justify-between gap-3">
              <span className="text-xs text-slate-500">
                Original order quantities vs. server-adjusted/isolated demand are tracked separately in MySQL.
              </span>
              <Button
                type="button"
                onClick={() => void runB2BAggregation()}
                disabled={aggregatingB2B}
              >
                {aggregatingB2B ? 'Aggregating...' : 'Aggregate B2B Demand'}
              </Button>
            </div>

            {b2bError && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                {b2bError}
              </div>
            )}

            {b2bResult && (
              <div className="space-y-2">
                {b2bResult.observations_upserted === 0 && b2bResult.quarantined_count === 0 ? (
                  <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                    No confirmed B2B demand observations or quarantine records matched the selected date range.
                  </p>
                ) : (
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[11px] text-slate-500">Observations Processed</div>
                      <div className="text-lg font-semibold text-slate-900">
                        {b2bResult.observations_upserted}
                      </div>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[11px] text-slate-500">Bulk / Tender Isolated</div>
                      <div className="text-lg font-semibold text-slate-900">
                        {b2bResult.bulk_tender_orders_isolated}
                      </div>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[11px] text-slate-500">Adjustments Applied</div>
                      <div className="text-lg font-semibold text-indigo-700">
                        {b2bResult.adjustments_applied}
                      </div>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[11px] text-slate-500">Censored Days Marked</div>
                      <div className="text-lg font-semibold text-slate-900">
                        {b2bResult.censored_days_marked}
                      </div>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                      <div className="text-[11px] text-slate-500">Quarantined Records</div>
                      <div className="text-lg font-semibold text-amber-700">
                        {b2bResult.quarantined_count}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-indigo-600" />
              <CardTitle>ModelRun Lifecycle &amp; Drift Status</CardTitle>
            </div>
            <CardDescription>
              Evaluate operational forecast drift and inspect ModelRun status. Full .joblib weight retraining runs offline via the external CLI worker (cron / Task Scheduler), not automatically or inside HTTP requests.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {ALL_HORIZONS.map((h) => (
                  <Button
                    key={`drift-${h}`}
                    type="button"
                    size="sm"
                    variant={driftHorizon === h ? 'primary' : 'outline'}
                    onClick={() => setDriftHorizon(h)}
                  >
                    {h}d
                  </Button>
                ))}
              </div>
              <Button
                type="button"
                variant="outline"
                onClick={() => void runDriftCheck()}
                disabled={runningDriftCheck}
              >
                <RefreshCw className={`mr-1.5 h-4 w-4 ${runningDriftCheck ? 'animate-spin' : ''}`} />
                {runningDriftCheck ? 'Checking Drift...' : 'Run Drift & ModelRun Check'}
              </Button>
            </div>

            {driftError && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                {driftError}
              </div>
            )}

            {driftResult ? (
              <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-800">
                    Run #{driftResult.model_run_id} ({driftResult.model_version}, {driftResult.horizon_days}d)
                  </span>
                  <Badge className={getDriftBadgeClass(driftResult.drift_status)}>
                    Drift: {driftResult.drift_status}
                  </Badge>
                  <Badge
                    className={
                      driftResult.is_active
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                        : 'border-slate-200 bg-slate-100 text-slate-700'
                    }
                  >
                    {driftResult.is_active ? 'Active ModelRun' : 'Inactive ModelRun'}
                  </Badge>
                </div>
                <p className="text-slate-600">{getDriftExplanation(driftResult.drift_status)}</p>
              </div>
            ) : (
              <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                Run a drift check to inspect the current ModelRun lifecycle and operational drift status (`healthy`, `warning`, `drift_detected`, or `not_evaluated`).
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-indigo-600" />
            <CardTitle>Persisted Forecast History (M12-27)</CardTitle>
          </div>
          <CardDescription>
            Inspect persisted MySQL forecast runs and linked ModelRun metadata for an M01 product.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-48 space-y-1">
              <label
                htmlFor="history-product-id"
                className="text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                M01 Product ID
              </label>
              <Input
                id="history-product-id"
                type="number"
                min={1}
                value={historyProductId}
                onChange={(e) => setHistoryProductId(e.target.value)}
                placeholder="e.g. 1"
              />
            </div>
            <Button
              type="button"
              variant="outline"
              onClick={() => void loadForecastHistory(undefined, 0)}
              disabled={loadingHistory}
            >
              {loadingHistory ? 'Loading History...' : 'Load Forecast History'}
            </Button>
          </div>

          {historyError && (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              {historyError}
            </div>
          )}

          {historyData && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                <span>
                  Product #{historyData.product_id} (<span className="font-mono">{historyData.stock_code}</span>) — {historyData.total} total record(s)
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={loadingHistory || historyOffset <= 0}
                    onClick={() =>
                      void loadForecastHistory(
                        historyData.product_id,
                        Math.max(0, historyOffset - historyData.limit)
                      )
                    }
                  >
                    Previous
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={loadingHistory || historyOffset + historyData.items.length >= historyData.total}
                    onClick={() =>
                      void loadForecastHistory(
                        historyData.product_id,
                        historyOffset + historyData.limit
                      )
                    }
                  >
                    Next
                  </Button>
                </div>
              </div>

              {historyData.items.length === 0 ? (
                <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-4 text-center text-xs text-slate-500">
                  No persisted forecast history found for product #{historyData.product_id}.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                      <tr>
                        <th className="px-3 py-2">Forecast Date</th>
                        <th className="px-3 py-2">Horizon</th>
                        <th className="px-3 py-2">Predicted Qty</th>
                        <th className="px-3 py-2">Model Version</th>
                        <th className="px-3 py-2">Status Flag</th>
                        <th className="px-3 py-2">Drift</th>
                        <th className="px-3 py-2">Created At</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white text-slate-700">
                      {historyData.items.map((row) => (
                        <tr key={row.id}>
                          <td className="px-3 py-2 font-mono">{row.forecast_date}</td>
                          <td className="px-3 py-2">{row.horizon_days}d</td>
                          <td className="px-3 py-2 font-semibold">{row.predicted_quantity}</td>
                          <td className="px-3 py-2">{row.model_version}</td>
                          <td className="px-3 py-2">{row.status_flag}</td>
                          <td className="px-3 py-2">
                            <Badge className={getDriftBadgeClass(row.drift_status)}>
                              {row.drift_status}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-slate-500">
                            {new Date(row.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-amber-600" />
              <CardTitle>Demand Quarantine Queue (Read-Only, M12-30)</CardTitle>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label="Quarantine status filter"
                value={quarantineStatusFilter}
                onChange={(e) => {
                  const nextStatus = e.target.value
                  setQuarantineStatusFilter(nextStatus)
                  void loadQuarantine(0, nextStatus)
                }}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="">All Statuses</option>
                <option value="open">Open</option>
                <option value="resolved">Resolved</option>
              </select>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void loadQuarantine(quarantineOffset)}
                disabled={loadingQuarantine}
              >
                <RefreshCw className={`mr-1 h-3.5 w-3.5 ${loadingQuarantine ? 'animate-spin' : ''}`} />
                Refresh
              </Button>
            </div>
          </div>
          <CardDescription>
            Malformed or unmapped demand records captured during aggregation so forecasting pipelines are not aborted.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {quarantineError && (
            <div className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{quarantineError}</span>
            </div>
          )}

          {loadingQuarantine && !quarantineData ? (
            <p className="text-xs text-slate-500">Loading quarantined demand records...</p>
          ) : !quarantineData || quarantineData.items.length === 0 ? (
            <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-4 text-center text-xs text-slate-500">
              No quarantined demand records found.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span>{quarantineData.total} quarantined record(s)</span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={loadingQuarantine || quarantineOffset <= 0}
                    onClick={() =>
                      void loadQuarantine(Math.max(0, quarantineOffset - quarantineData.limit))
                    }
                  >
                    Previous
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={
                      loadingQuarantine ||
                      quarantineOffset + quarantineData.items.length >= quarantineData.total
                    }
                    onClick={() =>
                      void loadQuarantine(quarantineOffset + quarantineData.limit)
                    }
                  >
                    Next
                  </Button>
                </div>
              </div>

              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Source</th>
                      <th className="px-3 py-2">SKU / Product</th>
                      <th className="px-3 py-2">Qty (UoM)</th>
                      <th className="px-3 py-2">Reason</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Quarantined At</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white text-slate-700">
                    {quarantineData.items.map((item) => (
                      <tr key={item.id}>
                        <td className="px-3 py-2">
                          <div className="font-medium">{item.source_type}</div>
                          <div className="font-mono text-[11px] text-slate-500">
                            {item.source_reference}
                          </div>
                        </td>
                        <td className="px-3 py-2 font-mono">
                          {item.stock_code ?? (item.product_id != null ? `#${item.product_id}` : '—')}
                        </td>
                        <td className="px-3 py-2">{formatPayloadUomQty(item.raw_payload)}</td>
                        <td className="px-3 py-2">
                          <div className="font-semibold text-amber-900">{item.failure_code}</div>
                          <div className="text-slate-600">{item.failure_reason}</div>
                        </td>
                        <td className="px-3 py-2">
                          <Badge className="border-amber-200 bg-amber-50 text-amber-900">
                            {item.quarantine_status}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-slate-500">
                          {new Date(item.quarantined_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <ModelMetricsPanel metrics={modelMetrics} info={modelInfo} loading={loadingMeta} />
    </div>
  )
}
