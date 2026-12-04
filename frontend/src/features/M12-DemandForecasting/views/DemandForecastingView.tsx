import { Database, LineChart, Play, Search } from 'lucide-react'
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
import { ForecastHorizonChart } from '../components/ForecastHorizonChart'
import { ModelMetricsPanel } from '../components/ModelMetricsPanel'
import { useDemandForecast } from '../hooks/useDemandForecast'
import type { SupportedHorizon } from '../types'

const ALL_HORIZONS: SupportedHorizon[] = [7, 15, 30, 90]

export function DemandForecastingView() {
  const { activeWorkspace } = useWorkspace()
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
  } = useDemandForecast(activeWorkspace)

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
                      onClick={() => setSelectedSku(item.stock_code)}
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
                {inferenceMode === 'catalog_lookup' ? (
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
            <Badge className="border-emerald-200 bg-emerald-50 text-emerald-800">
              {forecast.source_label}
            </Badge>
            <span>Model: {forecast.model_version}</span>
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

      <ModelMetricsPanel metrics={modelMetrics} info={modelInfo} loading={loadingMeta} />
    </div>
  )
}
