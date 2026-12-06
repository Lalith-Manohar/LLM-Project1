import { useEffect, useState, type FormEvent } from 'react'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Select,
  StatusBadge,
} from '@/components/shared'
import type { Product } from '@/features/M01-ProductManagement/types'
import type { Supplier } from '@/features/M02-SupplierManagement/types'
import type { WorkspaceId } from '@/types/workspace'
import { calculateSimulation, formatM11ApiError } from '../services/m11Api'
import type { ForecastHorizon, LeadTimeRiskStatus, SimulatorCalculateResponse } from '../types'

interface SimulatorPrefill {
  product_id: number
  stock_code: string
  recommended_order_qty: number
  supplier_id?: number | null
  horizon_days?: number
}

interface SimulatorPanelProps {
  products: Product[]
  suppliers: Supplier[]
  workspace: WorkspaceId
  initialPrefill?: SimulatorPrefill | null
  onDraftPoFromSimulation?: (prefill: {
    productId: number
    supplierId: number | null
    quantity: string
  }) => void
}

const RISK_BADGE_MAP: Record<
  LeadTimeRiskStatus,
  { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' | 'info' }
> = {
  LOW: { label: 'LOW RISK', variant: 'success' },
  AT_RISK: { label: 'AT RISK', variant: 'danger' },
  UNAVAILABLE: { label: 'UNAVAILABLE', variant: 'warning' },
}

export function SimulatorPanel({
  products,
  suppliers,
  workspace,
  initialPrefill = null,
  onDraftPoFromSimulation,
}: SimulatorPanelProps) {
  const [productId, setProductId] = useState(
    initialPrefill ? String(initialPrefill.product_id) : products[0] ? String(products[0].id) : ''
  )
  const [supplierId, setSupplierId] = useState(
    initialPrefill?.supplier_id ? String(initialPrefill.supplier_id) : ''
  )
  const [horizon, setHorizon] = useState<ForecastHorizon>(
    initialPrefill?.horizon_days === 7 ||
      initialPrefill?.horizon_days === 15 ||
      initialPrefill?.horizon_days === 30 ||
      initialPrefill?.horizon_days === 90
      ? initialPrefill.horizon_days
      : 30
  )
  const [forecastOverride, setForecastOverride] = useState('')
  const [safetyFactorOverride, setSafetyFactorOverride] = useState('')
  const [leadTimeOverride, setLeadTimeOverride] = useState('')
  const [simulatedPoQty, setSimulatedPoQty] = useState(
    initialPrefill ? String(initialPrefill.recommended_order_qty) : '0'
  )

  useEffect(() => {
    if (!initialPrefill) return
    setProductId(String(initialPrefill.product_id))
    if (initialPrefill.supplier_id) {
      setSupplierId(String(initialPrefill.supplier_id))
    }
    if (
      initialPrefill.horizon_days === 7 ||
      initialPrefill.horizon_days === 15 ||
      initialPrefill.horizon_days === 30 ||
      initialPrefill.horizon_days === 90
    ) {
      setHorizon(initialPrefill.horizon_days)
    }
    setSimulatedPoQty(String(initialPrefill.recommended_order_qty))
  }, [initialPrefill])

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<SimulatorCalculateResponse | null>(null)

  const canDraftPo = workspace === 'purchase_manager' || workspace === 'store_manager'

  async function handleRunSimulation(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const pid = Number(productId)
    if (!Number.isInteger(pid) || pid <= 0) {
      setError('Please select a valid product.')
      return
    }
    const simQtyNum = Number(simulatedPoQty || '0')
    if (!Number.isFinite(simQtyNum) || simQtyNum < 0) {
      setError('Simulated PO quantity cannot be negative.')
      return
    }

    setLoading(true)
    try {
      const res = await calculateSimulation(
        {
          product_id: pid,
          supplier_id: supplierId ? Number(supplierId) : null,
          forecast_horizon_days: horizon,
          forecast_override: forecastOverride.trim() || null,
          safety_factor_override: safetyFactorOverride.trim() || null,
          lead_time_override_days: leadTimeOverride.trim() ? Number(leadTimeOverride.trim()) : null,
          simulated_po_quantity: (simulatedPoQty.trim() || '0'),
        },
        workspace
      )
      setResult(res)
    } catch (err) {
      setError(formatM11ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Stateless Purchase Planning Simulator</CardTitle>
          <CardDescription>
            Evaluate what-if replenishment scenarios using live 5-metric inventory, ML/override
            demand, and DDR-01 supplier lead-time risk without creating a Purchase Order.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {initialPrefill && (
            <div className="mb-4 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs text-indigo-900">
              Prefilled from M14 Predictive Planner: <span className="font-mono font-semibold">{initialPrefill.stock_code}</span> (Product #{initialPrefill.product_id}), Recommended Order Qty: <span className="font-semibold">{initialPrefill.recommended_order_qty}</span>.
            </div>
          )}
          {error && (
            <div className="mb-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
              {error}
            </div>
          )}

          <form onSubmit={handleRunSimulation} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <Select
              label="Product"
              aria-label="Simulator Product"
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              options={products.map((p) => ({
                value: String(p.id),
                label: `${p.stock_code} — ${p.description}`,
              }))}
              placeholder="Select product..."
            />
            <Select
              label="Supplier (optional)"
              aria-label="Simulator Supplier"
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
              options={[
                { value: '', label: 'Auto (Preferred / Default)' },
                ...suppliers.map((s) => ({
                  value: String(s.id),
                  label: `${s.supplier_name} (#${s.id})`,
                })),
              ]}
            />
            <Select
              label="Forecast Horizon"
              aria-label="Simulator Horizon"
              value={String(horizon)}
              onChange={(e) => setHorizon(Number(e.target.value) as ForecastHorizon)}
              options={[
                { value: '7', label: '7 Days' },
                { value: '15', label: '15 Days' },
                { value: '30', label: '30 Days' },
                { value: '90', label: '90 Days' },
              ]}
            />
            <Input
              label="Simulated PO Qty"
              aria-label="Simulated PO Qty"
              value={simulatedPoQty}
              onChange={(e) => setSimulatedPoQty(e.target.value)}
            />
            <Input
              label="Forecast Override (optional)"
              aria-label="Forecast Override"
              placeholder="Auto from M12"
              value={forecastOverride}
              onChange={(e) => setForecastOverride(e.target.value)}
            />
            <Input
              label="Safety Factor Override (>= 1.00)"
              aria-label="Safety Factor Override"
              placeholder="Default 1.20"
              value={safetyFactorOverride}
              onChange={(e) => setSafetyFactorOverride(e.target.value)}
            />
            <Input
              label="Lead Time Override (days)"
              aria-label="Lead Time Override"
              type="number"
              min={1}
              max={365}
              placeholder="Auto (DDR-01)"
              value={leadTimeOverride}
              onChange={(e) => setLeadTimeOverride(e.target.value)}
            />
            <div className="flex items-end">
              <Button type="submit" disabled={loading} className="w-full">
                {loading ? 'Calculating...' : 'Run Simulation'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {result && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>
                  {result.stock_code} — {result.description}
                </CardTitle>
                <CardDescription>
                  Forecast Source: <strong>{result.forecast_source}</strong> | Lead-Time Source:{' '}
                  <strong>{result.lead_time_source}</strong>
                </CardDescription>
              </div>
              <StatusBadge variant={RISK_BADGE_MAP[result.lead_time_risk_status].variant}>
                {RISK_BADGE_MAP[result.lead_time_risk_status].label}
              </StatusBadge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Physical Stock</div>
                <div className="font-mono text-lg font-semibold">{result.physical_stock}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Reserved Stock</div>
                <div className="font-mono text-lg font-semibold">{result.reserved_stock}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Available Stock</div>
                <div className="font-mono text-lg font-semibold">{result.available_stock}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Incoming Stock</div>
                <div className="font-mono text-lg font-semibold">{result.incoming_stock}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Projected Available</div>
                <div className="font-mono text-lg font-semibold">
                  {result.projected_available_stock}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <div className="text-xs text-slate-500">
                  Forecast Demand ({result.forecast_horizon_days}d)
                </div>
                <div className="font-mono font-medium">{result.forecast_demand}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Lead-Time Demand</div>
                <div className="font-mono font-medium">{result.lead_time_demand ?? 'N/A'}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">
                  Risk Threshold (× {result.safety_factor})
                </div>
                <div className="font-mono font-medium">
                  {result.replenishment_risk_threshold ?? 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Suggested PO Quantity</div>
                <div className="font-mono font-semibold text-indigo-600 dark:text-indigo-400">
                  {result.suggested_po_quantity !== null ? result.suggested_po_quantity : 'UNAVAILABLE'}
                </div>
              </div>
            </div>

            <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700 dark:bg-slate-900 dark:text-slate-300">
              {result.explanation}
              {result.simulated_ending_stock !== null && (
                <div className="mt-1 font-mono text-xs text-slate-500">
                  Simulated Ending Stock (with +{result.simulated_po_quantity}):{' '}
                  {result.simulated_ending_stock}
                </div>
              )}
            </div>

            {canDraftPo &&
              onDraftPoFromSimulation &&
              result.suggested_po_quantity !== null &&
              result.suggested_po_quantity > 0 && (
                <div className="flex justify-end">
                  <Button
                    type="button"
                    onClick={() =>
                      onDraftPoFromSimulation({
                        productId: result.product_id,
                        supplierId: result.supplier_id,
                        quantity: String(result.suggested_po_quantity),
                      })
                    }
                  >
                    Draft PO for {result.suggested_po_quantity} Units
                  </Button>
                </div>
              )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
