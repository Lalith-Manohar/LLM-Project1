import { useState } from 'react'
import { ArrowRight, RefreshCw, Search, ShieldAlert } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  TableBody,
  TableCell,
  TableElement as Table,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { InventoryRecommendPanel, type RecommendPrefill } from '../components/InventoryRecommendPanel'
import { PlannerKpiCards } from '../components/PlannerKpiCards'
import { SkuEvaluationModal } from '../components/SkuEvaluationModal'
import { usePredictivePlanner } from '../hooks/usePredictivePlanner'
import type { RiskStatus } from '../types'

const HORIZON_OPTIONS = [7, 15, 30, 90]

const RISK_BADGE_CLASSES: Record<RiskStatus, string> = {
  CRITICAL: 'border-red-200 bg-red-50 text-red-800',
  ELEVATED: 'border-amber-200 bg-amber-50 text-amber-900',
  SAFE: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  UNAVAILABLE: 'border-slate-200 bg-slate-100 text-slate-700',
}

export function PredictivePlannerView() {
  const { activeWorkspace } = useWorkspace()
  const [calcPrefill, setCalcPrefill] = useState<RecommendPrefill | null>(null)
  const {
    horizonDays,
    setHorizonDays,
    riskFilter,
    setRiskFilter,
    searchQuery,
    setSearchQuery,
    page,
    setPage,
    data,
    loading,
    error,
    reload,
    selectedEvaluation,
    setSelectedEvaluation,
    evaluatingSku,
    inspectSku,
  } = usePredictivePlanner(activeWorkspace)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-indigo-600" />
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              M14 — Predictive Planner
            </h1>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Replenishment risk classification combining M12 demand forecasts, M09 5-metric live stock, and M02 verified supplier lead times.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {HORIZON_OPTIONS.map((h) => (
            <Button
              key={h}
              type="button"
              size="sm"
              variant={horizonDays === h ? 'primary' : 'outline'}
              onClick={() => setHorizonDays(h)}
            >
              {h}d Horizon
            </Button>
          ))}
          <Button type="button" size="sm" variant="outline" onClick={() => void reload()} disabled={loading}>
            <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        </div>
      </div>

      <PlannerKpiCards
        summary={data?.summary ?? null}
        activeFilter={riskFilter}
        onSelectFilter={setRiskFilter}
      />

      <InventoryRecommendPanel workspace={activeWorkspace} prefill={calcPrefill} />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>SKU Replenishment Risk Matrix</CardTitle>
              <CardDescription>
                DDR-01 / DDR-02 / DDR-03 compliant: Incoming POs exclude drafts; missing supplier lead times are explicitly marked UNAVAILABLE.
              </CardDescription>
            </div>
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search SKU or description..."
                className="pl-9"
              />
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </div>
          )}

          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>SKU</TableHead>
                  <TableHead className="text-right">Physical</TableHead>
                  <TableHead className="text-right">Reserved</TableHead>
                  <TableHead className="text-right">Available</TableHead>
                  <TableHead className="text-right">Incoming</TableHead>
                  <TableHead className="text-right">Projected</TableHead>
                  <TableHead>Supplier &amp; Lead Time</TableHead>
                  <TableHead className="text-right">LT Demand</TableHead>
                  <TableHead>Risk</TableHead>
                  <TableHead className="text-right">Reorder Qty</TableHead>
                  <TableHead className="text-right">M11 Handoff</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {loading && !data ? (
                  <TableRow>
                    <TableCell colSpan={11} className="py-8 text-center text-sm text-slate-500">
                      Evaluating active M01 SKUs...
                    </TableCell>
                  </TableRow>
                ) : !data || data.items.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={11} className="py-8 text-center text-sm text-slate-500">
                      No active M01 SKUs match the current filter.
                    </TableCell>
                  </TableRow>
                ) : (
                  data.items.map((row) => (
                    <TableRow key={row.product_id}>
                      <TableCell>
                        <div className="font-mono text-xs font-semibold text-slate-900">
                          {row.stock_code}
                        </div>
                        <div className="max-w-[180px] truncate text-xs text-slate-500">
                          {row.description}
                        </div>
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs">
                        {row.stock_metrics.physical_stock}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs text-slate-500">
                        {row.stock_metrics.reserved_stock}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs font-medium">
                        {row.stock_metrics.available_stock}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs text-indigo-700">
                        {row.stock_metrics.incoming_stock}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs font-semibold">
                        {row.stock_metrics.projected_available_stock}
                      </TableCell>
                      <TableCell className="text-xs">
                        {row.supplier_info.lead_time_days !== null ? (
                          <div>
                            <div className="font-medium text-slate-900">
                              {row.supplier_info.supplier_name}
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {row.supplier_info.lead_time_days}d ({row.supplier_info.lead_time_source})
                            </div>
                          </div>
                        ) : (
                          <Badge className={RISK_BADGE_CLASSES.UNAVAILABLE}>UNAVAILABLE</Badge>
                        )}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs">
                        {row.calculation.lead_time_demand !== null
                          ? row.calculation.lead_time_demand.toFixed(2)
                          : '—'}
                      </TableCell>
                      <TableCell>
                        <Badge className={RISK_BADGE_CLASSES[row.risk_status]}>
                          {row.risk_status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-xs font-semibold">
                        {row.calculation.recommended_reorder_qty.toFixed(2)}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="flex justify-end gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              setCalcPrefill({
                                stock_code: row.stock_code,
                                current_stock: row.stock_metrics.available_stock,
                                lead_time_days: row.supplier_info.lead_time_days,
                              })
                            }
                          >
                            Calculate
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={evaluatingSku}
                            onClick={() => void inspectSku(row.product_id)}
                          >
                            M11 Preview
                            <ArrowRight className="ml-1 h-3 w-3" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>

          {data && data.total_pages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs text-slate-600">
              <span>
                Page {data.page} of {data.total_pages} ({data.total} SKUs)
              </span>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage(page - 1)}
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page >= data.total_pages}
                  onClick={() => setPage(page + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {selectedEvaluation && (
        <SkuEvaluationModal
          evaluation={selectedEvaluation}
          onClose={() => setSelectedEvaluation(null)}
        />
      )}
    </div>
  )
}
