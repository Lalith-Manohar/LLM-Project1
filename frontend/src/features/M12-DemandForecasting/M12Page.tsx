import { useEffect, useState } from 'react'
import { ApiError, apiClient } from '@/services/api/client'

interface ForecastHorizonItem {
  horizon_days: number
  predicted_demand: number
  model_name?: string
}

interface PredictResponse {
  stock_code: string
  forecasts?: ForecastHorizonItem[]
  predictions?: Record<string, number>
}

export function M12Page() {
  const [stockCode, setStockCode] = useState('85123A')
  const [horizons, setHorizons] = useState<number[]>([7, 15, 30, 90])
  const [metrics, setMetrics] = useState<Record<string, unknown> | null>(null)
  const [result, setResult] = useState<PredictResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiClient
      .get<{ horizons?: number[] }>('/api/v1/forecast/horizons')
      .then((res) => {
        if (Array.isArray(res.horizons) && res.horizons.length > 0) setHorizons(res.horizons)
      })
      .catch(() => {})
    apiClient
      .get<Record<string, unknown>>('/api/v1/forecast/model-metrics')
      .then(setMetrics)
      .catch(() => {})
  }, [])

  const handlePredict = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await apiClient.post<PredictResponse>('/api/v1/forecast/predict', {
        stock_code: stockCode.trim(),
        horizons,
      })
      setResult(res)
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === 'string' ? err.detail : 'Forecast request failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">M12 — Demand Forecasting</h2>
        <p className="text-sm text-slate-500">Multi-horizon ML demand forecasts (7, 15, 30, 90 days) from pre-trained models.</p>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <form onSubmit={handlePredict} className="flex flex-wrap items-center gap-3 rounded-lg border bg-white p-4">
        <input
          required
          placeholder="Stock Code (e.g. 85123A)"
          value={stockCode}
          onChange={(e) => setStockCode(e.target.value)}
          className="rounded border px-3 py-1.5 text-sm"
        />
        <button type="submit" disabled={loading} className="rounded bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50">
          {loading ? 'Forecasting...' : 'Run Forecast'}
        </button>
      </form>

      {result && (
        <div className="rounded-lg border bg-white p-4 space-y-3">
          <h3 className="font-semibold text-slate-900">Forecast for {result.stock_code}</h3>
          {result.forecasts && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {result.forecasts.map((f) => (
                <div key={f.horizon_days} className="rounded border p-3">
                  <div className="text-xs text-slate-500">{f.horizon_days}-Day Demand</div>
                  <div className="text-lg font-semibold">{Number(f.predicted_demand).toFixed(2)} units</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {metrics && (
        <div className="rounded-lg border bg-white p-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-900">Active Model Evaluation Metrics</h3>
          <pre className="max-h-60 overflow-auto rounded bg-slate-50 p-3 text-xs text-slate-700">
            {JSON.stringify(metrics, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}
