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

const SOURCE_LABELS: Record<string, string> = {
  ml_historical: 'ML Historical Pipeline',
  persisted_mysql: 'Persisted MySQL Forecast',
  operational_fallback: 'Operational Fallback (M01)',
}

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
    persistToDb,
    setPersistToDb,
    forecast,
    modelMetrics,
    modelInfo,
    loadingForecast,
    loadingCatalog,
    loadingMeta,
    error,
    runForecast,
  } = useDemandForecast(activeWorkspace)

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
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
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
              {SOURCE_LABELS[forecast.source] ?? forecast.source}
            </Badge>
            <span>Model: {forecast.model_version}</span>
            {forecast.persisted_to_db && (
              <Badge className="border-indigo-200 bg-indigo-50 text-indigo-800">
                Persisted ({forecast.persisted_runs.length} rows)
              </Badge>
            )}
          </div>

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
