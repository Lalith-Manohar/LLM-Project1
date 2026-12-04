import { useEffect, useState } from 'react'
import { AlertTriangle, Calculator } from 'lucide-react'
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
import type { WorkspaceId } from '@/types/workspace'
import { formatPlannerApiError, requestInventoryRecommendation } from '../services/plannerApi'
import type { InventoryRecommendResponse, RiskStatus } from '../types'

const RISK_BADGE_CLASSES: Record<RiskStatus, string> = {
  CRITICAL: 'border-red-200 bg-red-50 text-red-800',
  ELEVATED: 'border-amber-200 bg-amber-50 text-amber-900',
  SAFE: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  UNAVAILABLE: 'border-slate-200 bg-slate-100 text-slate-700',
}

export interface RecommendPrefill {
  stock_code: string
  current_stock: number
  lead_time_days: number | null
}

interface InventoryRecommendPanelProps {
  workspace: WorkspaceId
  prefill?: RecommendPrefill | null
}

export function InventoryRecommendPanel({ workspace, prefill }: InventoryRecommendPanelProps) {
  const [stockCode, setStockCode] = useState('85123A')
  const [currentStock, setCurrentStock] = useState('100')
  const [leadTimeDays, setLeadTimeDays] = useState('')
  const [reviewPeriodDays, setReviewPeriodDays] = useState('7')
  const [safetyStockDays, setSafetyStockDays] = useState('3')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [unavailableReason, setUnavailableReason] = useState<string | null>(null)
  const [result, setResult] = useState<InventoryRecommendResponse | null>(null)

  useEffect(() => {
    if (!prefill) return
    setStockCode(prefill.stock_code)
    setCurrentStock(String(Math.max(0, prefill.current_stock)))
    setLeadTimeDays(prefill.lead_time_days !== null ? String(prefill.lead_time_days) : '')
    setResult(null)
    setError(null)
    setUnavailableReason(null)
  }, [prefill])

  const handleCalculate = async () => {
    setError(null)
    setUnavailableReason(null)

    const trimmedSku = stockCode.trim()
    if (!trimmedSku) {
      setError('Enter a valid SKU stock code.')
      return
    }

    const parsedStock = Number(currentStock)
    if (!Number.isFinite(parsedStock) || parsedStock < 0) {
      setError('Live stock must be a non-negative number (>= 0).')
      return
    }

    // Strict DDR-01 / M14 boundary: never invent or default a missing supplier lead time.
    const trimmedLeadTime = leadTimeDays.trim()
    const parsedLeadTime = Number(trimmedLeadTime)
    if (!trimmedLeadTime || !Number.isFinite(parsedLeadTime) || parsedLeadTime < 1) {
      setResult(null)
      setUnavailableReason(
        'Supplier lead-time stockout risk is UNAVAILABLE: no verified supplier lead time (>= 1 day) was provided from M02 (supplier_products or suppliers). NEXORA never invents or defaults missing lead times.'
      )
      return
    }

    const parsedReview = Math.max(1, Math.min(180, Math.round(Number(reviewPeriodDays) || 7)))
    const parsedSafety = Math.max(0, Math.min(90, Number(safetyStockDays) || 0))

    setLoading(true)
    try {
      const res = await requestInventoryRecommendation(
        {
          stock_code: trimmedSku,
          current_stock: parsedStock,
          lead_time_days: Math.round(parsedLeadTime),
          review_period_days: parsedReview,
          safety_stock_days: parsedSafety,
          use_experimental: false,
        },
        workspace
      )
      setResult(res)
    } catch (err) {
      setError(formatPlannerApiError(err))
    } finally {
      setLoading(false)
    }
  }

  const conditionKey = (result?.stock_condition ?? 'UNAVAILABLE') as RiskStatus
  const badgeClass = RISK_BADGE_CLASSES[conditionKey] ?? RISK_BADGE_CLASSES.UNAVAILABLE

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <Calculator className="h-4 w-4 text-indigo-600" />
              <CardTitle>Deterministic Replenishment Calculator</CardTitle>
            </div>
            <CardDescription>
              Evaluates stockout risk and reorder quantity via{' '}
              <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">
                POST /api/v1/inventory/recommend
              </code>{' '}
              using M12 demand, M09 stock, and M02 verified supplier lead times.
            </CardDescription>
          </div>
          {unavailableReason && (
            <Badge className={RISK_BADGE_CLASSES.UNAVAILABLE}>UNAVAILABLE</Badge>
          )}
          {result && <Badge className={badgeClass}>{result.stock_condition}</Badge>}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              SKU Stock Code
            </label>
            <Input
              value={stockCode}
              onChange={(e) => setStockCode(e.target.value)}
              placeholder="e.g. 85123A"
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Live Stock (Units)
            </label>
            <Input
              type="number"
              min={0}
              step="1"
              value={currentStock}
              onChange={(e) => setCurrentStock(e.target.value)}
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Verified Lead Time (Days)
            </label>
            <Input
              type="number"
              min={1}
              max={180}
              step="1"
              value={leadTimeDays}
              onChange={(e) => setLeadTimeDays(e.target.value)}
              placeholder="Leave blank if unavailable"
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Review Cycle (Days)
            </label>
            <Input
              type="number"
              min={1}
              max={180}
              step="1"
              value={reviewPeriodDays}
              onChange={(e) => setReviewPeriodDays(e.target.value)}
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Safety Buffer (Days)
            </label>
            <Input
              type="number"
              min={0}
              max={90}
              step="0.5"
              value={safetyStockDays}
              onChange={(e) => setSafetyStockDays(e.target.value)}
              className="mt-1"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            Leave Verified Lead Time blank when no M02 supplier lead time is available to verify{' '}
            <span className="font-semibold text-slate-700">UNAVAILABLE</span> risk handling.
          </p>
          <Button type="button" onClick={() => void handleCalculate()} disabled={loading}>
            <Calculator className="mr-1.5 h-4 w-4" />
            {loading ? 'Calculating...' : 'Compute Recommendation'}
          </Button>
        </div>

        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {error}
          </div>
        )}

        {unavailableReason && (
          <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-700">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <span className="font-semibold text-slate-900">Risk Status: UNAVAILABLE.</span>{' '}
              {unavailableReason}
            </div>
          </div>
        )}

        {result && (
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-md border border-slate-200 bg-white p-3">
                <p className="text-xs text-slate-500">Forecast Demand ({result.coverage_period_days}d)</p>
                <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                  {result.forecast_demand.toFixed(2)} units
                </p>
                <p className="text-[11px] text-slate-500">
                  {result.daily_demand_rate.toFixed(2)} units / day
                </p>
              </div>
              <div className="rounded-md border border-slate-200 bg-white p-3">
                <p className="text-xs text-slate-500">Safety Stock ({result.safety_stock_days}d)</p>
                <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                  {result.safety_stock.toFixed(2)} units
                </p>
                <p className="text-[11px] text-slate-500">
                  Target Stock: {result.target_stock.toFixed(2)}
                </p>
              </div>
              <div className="rounded-md border border-slate-200 bg-white p-3">
                <p className="text-xs text-slate-500">Recommended Reorder</p>
                <p className="mt-1 text-lg font-bold tabular-nums text-indigo-700">
                  {result.recommended_purchase_quantity.toFixed(2)} units
                </p>
                <p className="text-[11px] text-slate-500">
                  On-hand: {result.current_stock.toFixed(2)}
                </p>
              </div>
              <div className="rounded-md border border-slate-200 bg-white p-3">
                <p className="text-xs text-slate-500">Stockout Risk Status</p>
                <div className="mt-1.5">
                  <Badge className={badgeClass}>{result.stock_condition}</Badge>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Model: {result.model_used}</p>
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-white p-3 text-xs text-slate-700">
              <p className="font-semibold text-slate-900">Directive: {result.recommendation}</p>
              <p className="mt-1 text-slate-600">{result.calculation_explanation}</p>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
