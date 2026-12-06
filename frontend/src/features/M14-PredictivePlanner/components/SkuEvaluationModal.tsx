import { useState } from 'react'
import { ArrowRight, Check, Copy, X } from 'lucide-react'
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from '@/components/shared'
import type { PlannerSkuEvaluation } from '../types'

interface SkuEvaluationModalProps {
  evaluation: PlannerSkuEvaluation
  onClose: () => void
  onSendToSimulator?: (evaluation: PlannerSkuEvaluation) => void
}

export function SkuEvaluationModal({
  evaluation,
  onClose,
  onSendToSimulator,
}: SkuEvaluationModalProps) {
  const [copied, setCopied] = useState(false)
  const { stock_metrics, supplier_info, calculation, handoff_payload } = evaluation
  const serializedPayload = JSON.stringify(handoff_payload, null, 2)

  const chartItems: Array<{
    label: string
    value: number | null
    barClass: string
  }> = [
    {
      label: 'Projected Available Stock',
      value: stock_metrics.projected_available_stock,
      barClass: 'bg-emerald-600',
    },
    {
      label: 'Lead-Time Demand',
      value: calculation.lead_time_demand,
      barClass: 'bg-indigo-600',
    },
    {
      label: 'Replenishment Risk Threshold',
      value: calculation.replenishment_risk_threshold,
      barClass: 'bg-amber-600',
    },
  ]
  const maxChartVal = Math.max(
    1,
    ...chartItems.map((item) => (item.value !== null ? Math.max(0, item.value) : 0))
  )

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(serializedPayload)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <Card className="max-h-[90vh] w-full max-w-2xl overflow-y-auto bg-white shadow-xl">
        <CardHeader className="flex flex-row items-start justify-between gap-4 border-b border-slate-100">
          <div>
            <CardTitle className="text-lg">
              {evaluation.stock_code} — {evaluation.description}
            </CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              Calculation Transparency &amp; M11 Purchase Planner Handoff
            </p>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </CardHeader>

        <CardContent className="space-y-5 p-5 text-sm">
          <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-5">
            <div>
              <p className="text-[11px] text-slate-500">Physical</p>
              <p className="font-semibold tabular-nums">{stock_metrics.physical_stock}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Reserved</p>
              <p className="font-semibold tabular-nums">{stock_metrics.reserved_stock}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Available</p>
              <p className="font-semibold tabular-nums">{stock_metrics.available_stock}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Incoming (Approved POs)</p>
              <p className="font-semibold tabular-nums">{stock_metrics.incoming_stock}</p>
            </div>
            <div>
              <p className="text-[11px] text-slate-500">Projected Available</p>
              <p className="font-semibold tabular-nums">{stock_metrics.projected_available_stock}</p>
            </div>
          </div>

          <div className="space-y-2 rounded-lg border border-slate-200 p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Replenishment Math ({calculation.forecast_horizon_days}d Horizon)
              </span>
              <Badge>{evaluation.risk_status}</Badge>
            </div>
            <p className="text-xs text-slate-700">{calculation.formula_notes}</p>
            {evaluation.horizon_risk_note && (
              <p className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-900">
                {evaluation.horizon_risk_note}
              </p>
            )}
            <div className="grid grid-cols-2 gap-2 pt-1 text-xs text-slate-600 sm:grid-cols-3">
              <div>
                Supplier:{' '}
                <span className="font-medium text-slate-900">
                  {supplier_info.supplier_name ?? 'None'}
                </span>
              </div>
              <div>
                Lead Time:{' '}
                <span className="font-medium text-slate-900">
                  {supplier_info.lead_time_days !== null
                    ? `${supplier_info.lead_time_days}d (${supplier_info.lead_time_source})`
                    : 'UNAVAILABLE'}
                </span>
              </div>
              <div>
                Days of Cover (Avail / Proj):{' '}
                <span className="font-medium text-slate-900">
                  {calculation.days_of_cover_available ?? '—'}d /{' '}
                  {calculation.days_of_cover_projected ?? '—'}d
                </span>
              </div>
            </div>
          </div>

          <div className="space-y-3 rounded-lg border border-slate-200 p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Replenishment Comparison ({evaluation.base_uom})
              </span>
              <span className="text-[11px] text-slate-500">
                {calculation.forecast_horizon_days}d Horizon
              </span>
            </div>
            <div className="space-y-2.5">
              {chartItems.map((item) => {
                const isUnavailable = item.value === null
                const numericVal = item.value !== null ? Math.max(0, item.value) : 0
                const widthPct = Math.min(100, Math.round((numericVal / maxChartVal) * 100))
                return (
                  <div key={item.label} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{item.label}</span>
                      <span className="tabular-nums text-slate-900">
                        {isUnavailable
                          ? 'UNAVAILABLE'
                          : `${numericVal.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${evaluation.base_uom}`}
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                      {!isUnavailable && (
                        <div
                          className={`h-full rounded-full ${item.barClass} transition-all duration-300`}
                          style={{ width: `${Math.max(numericVal > 0 ? 4 : 0, widthPct)}%` }}
                        />
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
            {(calculation.lead_time_demand === null ||
              calculation.replenishment_risk_threshold === null) && (
              <p className="text-[11px] text-slate-500">
                Lead-time demand and replenishment risk threshold are unavailable because no verified supplier lead time is configured.
              </p>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                Send to Purchase Planner (M11) Handoff Payload
              </span>
              <div className="flex items-center gap-2">
                {onSendToSimulator && (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => onSendToSimulator(evaluation)}
                  >
                    Send to Purchase Simulator
                    <ArrowRight className="ml-1.5 h-3.5 w-3.5" />
                  </Button>
                )}
                <Button type="button" size="sm" variant="outline" onClick={() => void handleCopy()}>
                  {copied ? (
                    <>
                      <Check className="mr-1.5 h-3.5 w-3.5 text-emerald-600" />
                      Copied JSON
                    </>
                  ) : (
                    <>
                      <Copy className="mr-1.5 h-3.5 w-3.5" />
                      Copy M11 Payload
                    </>
                  )}
                </Button>
              </div>
            </div>
            <pre className="max-h-48 overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-xs text-slate-100">
              {serializedPayload}
            </pre>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
