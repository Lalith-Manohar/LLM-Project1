import { useState } from 'react'
import { ApiError, apiClient } from '@/services/api/client'

interface RecommendResponse {
  stock_code: string
  current_stock: number
  forecast_demand_horizon: number
  recommended_order_quantity: number
  reorder_point?: number
  stockout_risk?: string
  explanation?: string
}

export function M14Page() {
  const [stockCode, setStockCode] = useState('85123A')
  const [currentStock, setCurrentStock] = useState('50')
  const [leadTimeDays, setLeadTimeDays] = useState('7')
  const [reviewPeriodDays, setReviewPeriodDays] = useState('7')
  const [safetyDays, setSafetyDays] = useState('3')
  const [result, setResult] = useState<RecommendResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleRecommend = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await apiClient.post<RecommendResponse>('/api/v1/inventory/recommend', {
        stock_code: stockCode.trim(),
        current_stock: Number(currentStock),
        lead_time_days: Number(leadTimeDays),
        review_period_days: Number(reviewPeriodDays),
        safety_stock_days: Number(safetyDays),
      })
      setResult(res)
    } catch (err) {
      setError(err instanceof ApiError && typeof err.detail === 'string' ? err.detail : 'Recommendation request failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">M14 — Predictive Planner</h2>
        <p className="text-sm text-slate-500">Replenishment simulation using ML demand forecasts, lead time, and safety stock.</p>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <form onSubmit={handleRecommend} className="grid grid-cols-1 gap-3 rounded-lg border bg-white p-4 sm:grid-cols-6">
        <input required placeholder="Stock Code" value={stockCode} onChange={(e) => setStockCode(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={0} step="0.01" required placeholder="Current Stock" value={currentStock} onChange={(e) => setCurrentStock(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={1} max={180} required placeholder="Lead Time (d)" value={leadTimeDays} onChange={(e) => setLeadTimeDays(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={1} max={90} required placeholder="Review Period (d)" value={reviewPeriodDays} onChange={(e) => setReviewPeriodDays(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={0} step="0.5" required placeholder="Safety Days" value={safetyDays} onChange={(e) => setSafetyDays(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <button type="submit" disabled={loading} className="rounded bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50">
          {loading ? 'Calculating...' : 'Calculate'}
        </button>
      </form>

      {result && (
        <div className="rounded-lg border bg-white p-4 space-y-2 text-sm">
          <div className="font-semibold text-slate-900">Recommendation for {result.stock_code}</div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded border p-3">
              <div className="text-xs text-slate-500">Current Stock</div>
              <div className="text-lg font-semibold">{result.current_stock}</div>
            </div>
            <div className="rounded border p-3">
              <div className="text-xs text-slate-500">Recommended Order</div>
              <div className="text-lg font-semibold">{Number(result.recommended_order_quantity).toFixed(2)}</div>
            </div>
            {result.stockout_risk && (
              <div className="rounded border p-3">
                <div className="text-xs text-slate-500">Stockout Risk</div>
                <div className="text-lg font-semibold">{result.stockout_risk}</div>
              </div>
            )}
          </div>
          {result.explanation && <p className="text-xs text-slate-600">{result.explanation}</p>}
        </div>
      )}
    </div>
  )
}
