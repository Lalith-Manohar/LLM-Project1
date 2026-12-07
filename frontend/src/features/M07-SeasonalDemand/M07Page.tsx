import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingSpinner,
  PageHeader,
  Select,
  StatusBadge,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { parseEntityContext } from '@/utils/contextualNavigation'
import { listCategories } from '@/features/M01-ProductManagement/services/m01Api'
import type { Category } from '@/features/M01-ProductManagement/types'
import {
  fetchCompare,
  fetchDayOfWeek,
  fetchHeatmap,
  fetchMonthly,
  formatM07ApiError,
} from './services/m07Api'
import type {
  SeasonalityCompareResponse,
  SeasonalityDayOfWeekResponse,
  SeasonalityHeatmapResponse,
  SeasonalityMonthlyResponse,
  SourceOriginFilter,
} from './types'

type M07Tab = 'weekday' | 'heatmap' | 'monthly' | 'compare'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function heatCellBg(avgDaily: number, maxAvg: number): string {
  if (avgDaily <= 0 || maxAvg <= 0) {
    return 'bg-slate-50 text-slate-500 dark:bg-slate-900/60 dark:text-slate-400'
  }
  const ratio = avgDaily / maxAvg
  if (ratio >= 0.75) return 'bg-indigo-600 text-white dark:bg-indigo-500'
  if (ratio >= 0.5) return 'bg-indigo-400 text-white dark:bg-indigo-600/80'
  if (ratio >= 0.25) return 'bg-indigo-200 text-indigo-950 dark:bg-indigo-800/70 dark:text-indigo-100'
  return 'bg-indigo-50 text-indigo-900 dark:bg-indigo-950/50 dark:text-indigo-200'
}

// M07 Seasonal Demand Calendar: shows weekday patterns, monthly demand heatmaps, and
// period-over-period comparisons across separated UCI historical (GBP) and live (INR) data.
export function M07Page() {
  const { activeWorkspace } = useWorkspace()
  const [searchParams] = useSearchParams()
  const entityCtx = parseEntityContext(searchParams)
  const initialContextSku =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku ? entityCtx.sku : ''

  const [activeTab, setActiveTab] = useState<M07Tab>('weekday')
  const [sourceOrigin, setSourceOrigin] = useState<SourceOriginFilter>('all')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [stockCode, setStockCode] = useState(initialContextSku)

  useEffect(() => {
    if (entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku) {
      setStockCode(entityCtx.sku)
    }
  }, [entityCtx?.valid, entityCtx?.entityType, entityCtx?.entityId, entityCtx?.sku])
  const [categoryId, setCategoryId] = useState('')
  const [categories, setCategories] = useState<Category[]>([])

  const [periodAStart, setPeriodAStart] = useState('2010-01-01')
  const [periodAEnd, setPeriodAEnd] = useState('2010-12-31')
  const [periodBStart, setPeriodBStart] = useState('2011-01-01')
  const [periodBEnd, setPeriodBEnd] = useState('2011-12-09')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)

  const [dayOfWeekData, setDayOfWeekData] = useState<SeasonalityDayOfWeekResponse | null>(null)
  const [heatmapData, setHeatmapData] = useState<SeasonalityHeatmapResponse | null>(null)
  const [monthlyData, setMonthlyData] = useState<SeasonalityMonthlyResponse | null>(null)
  const [compareData, setCompareData] = useState<SeasonalityCompareResponse | null>(null)

  useEffect(() => {
    listCategories({ page: 1, page_size: 100 }, activeWorkspace)
      .then((res) => setCategories(res.items))
      .catch(() => {
        // Non-fatal: category dropdown remains optional
      })
  }, [activeWorkspace])

  const loadActiveTab = useCallback(async () => {
    setValidationError(null)
    if (activeTab !== 'compare' && startDate && endDate && startDate > endDate) {
      setValidationError('Start date cannot be after end date.')
      return
    }
    if (activeTab === 'compare') {
      if (!periodAStart || !periodAEnd || !periodBStart || !periodBEnd) {
        setValidationError('All four Period A and Period B dates are required.')
        return
      }
      if (periodAStart > periodAEnd || periodBStart > periodBEnd) {
        setValidationError('Each comparison window must have start date <= end date.')
        return
      }
    }

    setLoading(true)
    setError(null)
    const parsedCat = categoryId ? Number(categoryId) : undefined
    const baseParams = {
      source_origin: sourceOrigin,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      stock_code: stockCode.trim() || undefined,
      category_id: parsedCat && Number.isInteger(parsedCat) ? parsedCat : undefined,
    }

    try {
      if (activeTab === 'weekday') {
        setDayOfWeekData(await fetchDayOfWeek(baseParams, activeWorkspace))
      } else if (activeTab === 'heatmap') {
        setHeatmapData(await fetchHeatmap(baseParams, activeWorkspace))
      } else if (activeTab === 'monthly') {
        setMonthlyData(await fetchMonthly(baseParams, activeWorkspace))
      } else {
        setCompareData(
          await fetchCompare(
            {
              period_a_start: periodAStart,
              period_a_end: periodAEnd,
              period_b_start: periodBStart,
              period_b_end: periodBEnd,
              source_origin: sourceOrigin,
              stock_code: stockCode.trim() || undefined,
              category_id: parsedCat && Number.isInteger(parsedCat) ? parsedCat : undefined,
            },
            activeWorkspace
          )
        )
      }
    } catch (err) {
      setError(formatM07ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [
    activeTab,
    sourceOrigin,
    startDate,
    endDate,
    stockCode,
    categoryId,
    periodAStart,
    periodAEnd,
    periodBStart,
    periodBEnd,
    activeWorkspace,
  ])

  useEffect(() => {
    void loadActiveTab()
  }, [loadActiveTab])

  function handleFilterSubmit(e: FormEvent) {
    e.preventDefault()
    void loadActiveTab()
  }

  function handleClearFilters() {
    setSourceOrigin('all')
    setStartDate('')
    setEndDate('')
    setStockCode('')
    setCategoryId('')
    setValidationError(null)
  }

  const disclaimer =
    dayOfWeekData?.disclaimer ||
    heatmapData?.disclaimer ||
    monthlyData?.disclaimer ||
    compareData?.disclaimer ||
    'Observed historical patterns only; past seasonal demand surges or weekday concentrations do not guarantee future recurrence.'

  return (
    <div className="space-y-6">
      <PageHeader
        title="M07 — Seasonal Demand Calendar"
        description="Monthly and weekday gross positive demand intensity, recurring surges, multi-year overlays, and period comparisons."
      />

      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
        <strong>Observational Disclaimer:</strong> {disclaimer} Aggregate unit totals across mixed
        products are shown in raw units without implying cross-UoM equivalence.
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Filters & Source Selection</CardTitle>
          <CardDescription>
            UCI Historical (GBP, 2009–2011) and Live Operational (INR) streams are always displayed
            separately.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleFilterSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-6">
            <Select
              label="Source Origin"
              aria-label="Source Origin"
              value={sourceOrigin}
              onChange={(e) => setSourceOrigin(e.target.value as SourceOriginFilter)}
              options={[
                { value: 'all', label: 'All (Separated GBP & INR)' },
                { value: 'uci_historical', label: 'UCI Historical (GBP)' },
                { value: 'operational', label: 'Operational Store (INR)' },
              ]}
            />
            <Input
              label="Start Date"
              aria-label="Start Date"
              type="date"
              disabled={activeTab === 'compare'}
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <Input
              label="End Date"
              aria-label="End Date"
              type="date"
              disabled={activeTab === 'compare'}
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
            <Input
              label="SKU / Stock Code"
              aria-label="SKU / Stock Code"
              placeholder="e.g. 85123A"
              value={stockCode}
              onChange={(e) => setStockCode(e.target.value)}
            />
            <Select
              label="Category"
              aria-label="Category"
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              options={[
                { value: '', label: 'All Categories' },
                ...categories.map((c) => ({ value: String(c.id), label: c.name })),
              ]}
            />
            <div className="flex items-end gap-2">
              <Button type="submit" size="sm">
                Apply
              </Button>
              <Button type="button" size="sm" variant="secondary" onClick={handleClearFilters}>
                Clear
              </Button>
            </div>
          </form>
          {validationError && (
            <div className="mt-3 rounded border border-red-300 bg-red-50 p-2 text-xs text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
              {validationError}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'weekday' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('weekday')}
        >
          Weekday Patterns
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'heatmap' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('heatmap')}
        >
          Monthly Heatmap (12×7)
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'monthly' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('monthly')}
        >
          Monthly Surges & Overlays
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'compare' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('compare')}
        >
          Period Comparison
        </Button>
      </div>

      {activeTab === 'compare' && (
        <Card>
          <CardHeader>
            <CardTitle>Comparison Windows</CardTitle>
            <CardDescription>Select two independent date windows (Period B vs. Period A).</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-5">
            <Input
              label="Period A Start"
              aria-label="Period A Start"
              type="date"
              value={periodAStart}
              onChange={(e) => setPeriodAStart(e.target.value)}
            />
            <Input
              label="Period A End"
              aria-label="Period A End"
              type="date"
              value={periodAEnd}
              onChange={(e) => setPeriodAEnd(e.target.value)}
            />
            <Input
              label="Period B Start"
              aria-label="Period B Start"
              type="date"
              value={periodBStart}
              onChange={(e) => setPeriodBStart(e.target.value)}
            />
            <Input
              label="Period B End"
              aria-label="Period B End"
              type="date"
              value={periodBEnd}
              onChange={(e) => setPeriodBEnd(e.target.value)}
            />
            <div className="flex items-end">
              <Button type="button" onClick={() => void loadActiveTab()}>
                Compare Periods
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {loading ? (
        <div className="flex justify-center py-10">
          <LoadingSpinner label="Loading seasonal demand calendar..." />
        </div>
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadActiveTab()} />
      ) : (
        <>
          {activeTab === 'weekday' &&
            dayOfWeekData?.sources.map((src) => (
              <Card key={src.source_origin}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle>{src.label}</CardTitle>
                      <CardDescription>
                        Total Gross Units (Aggregated): <strong>{src.total_gross_units}</strong>{' '}|{' '}
                        Total Revenue: <strong>{src.currency} {src.total_gross_revenue}</strong>
                        {src.data_span.has_data && (
                          <> | Span: {src.data_span.start_date} to {src.data_span.end_date}</>
                        )}
                      </CardDescription>
                    </div>
                    <StatusBadge variant="info">
                      {src.source_origin === 'operational' ? 'Operational' : 'UCI Historical'} · {src.currency}
                    </StatusBadge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  {src.coverage.is_sparse && src.coverage.warning_message && (
                    <div className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
                      {src.coverage.warning_message}
                    </div>
                  )}
                  {!src.data_span.has_data ? (
                    <EmptyState
                      title="No demand records"
                      description={src.data_span.empty_state_reason ?? 'No matching records.'}
                    />
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                        <thead className="bg-slate-50 dark:bg-slate-900">
                          <tr>
                            <th className="px-3 py-2 text-left">Weekday</th>
                            <th className="px-3 py-2 text-right">Gross Units (Agg.)</th>
                            <th className="px-3 py-2 text-right">Revenue ({src.currency})</th>
                            <th className="px-3 py-2 text-right">Avg Daily Units</th>
                            <th className="px-3 py-2 text-right">Share %</th>
                            <th className="px-3 py-2 text-right">Calendar Days</th>
                            <th className="px-3 py-2 text-right">Zero-Demand Days</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                          {src.weekdays.map((wd) => (
                            <tr key={wd.weekday_index}>
                              <td className="px-3 py-2 font-medium">{wd.weekday_name}</td>
                              <td className="px-3 py-2 text-right font-mono">{wd.gross_units}</td>
                              <td className="px-3 py-2 text-right font-mono">{wd.gross_revenue}</td>
                              <td className="px-3 py-2 text-right font-mono">{wd.average_daily_units}</td>
                              <td className="px-3 py-2 text-right font-mono">
                                {wd.share_pct !== null ? `${wd.share_pct}%` : 'N/A'}
                              </td>
                              <td className="px-3 py-2 text-right font-mono">{wd.calendar_day_count}</td>
                              <td className="px-3 py-2 text-right font-mono">{wd.zero_demand_days}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}

          {activeTab === 'heatmap' &&
            heatmapData?.sources.map((src) => {
              const maxAvg = Math.max(
                0,
                ...src.cells.map((c) => Number(c.average_daily_units) || 0)
              )
              return (
                <Card key={src.source_origin}>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle>{src.label} — 12×7 Heatmap</CardTitle>
                        <CardDescription>
                          Reconciled Gross Units (Aggregated): <strong>{src.total_gross_units}</strong>
                          {src.partial_months.length > 0 && (
                            <> | Partial months: {src.partial_months.map((m) => MONTHS[m - 1]).join(', ')}</>
                          )}
                        </CardDescription>
                      </div>
                      <StatusBadge variant="info">{src.currency}</StatusBadge>
                    </div>
                  </CardHeader>
                  <CardContent>
                    {!src.data_span.has_data ? (
                      <EmptyState
                        title="No heatmap data"
                        description={src.data_span.empty_state_reason ?? 'No matching records.'}
                      />
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="min-w-full border-collapse text-xs">
                          <thead>
                            <tr>
                              <th className="p-2 text-left">Month</th>
                              {WEEKDAYS.map((w) => (
                                <th key={w} className="p-2 text-center">{w}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {MONTHS.map((mName, mIdx) => {
                              const monthNum = mIdx + 1
                              const isPartial = src.partial_months.includes(monthNum)
                              return (
                                <tr key={monthNum} className="border-t border-slate-200 dark:border-slate-800">
                                  <td className="p-2 font-medium whitespace-nowrap">
                                    {mName} {isPartial && <span className="text-[10px] text-amber-600">(Partial)</span>}
                                  </td>
                                  {WEEKDAYS.map((_, wIdx) => {
                                    const cell = src.cells.find(
                                      (c) => c.month === monthNum && c.weekday_index === wIdx
                                    )
                                    const avg = cell ? Number(cell.average_daily_units) : 0
                                    return (
                                      <td
                                        key={wIdx}
                                        className={`p-1.5 text-center font-mono ${heatCellBg(avg, maxAvg)}`}
                                        title={cell ? `${mName} ${WEEKDAYS[wIdx]}: ${cell.gross_units} units (${cell.average_daily_units}/day)` : ''}
                                      >
                                        <div>{cell ? cell.average_daily_units : '0.0000'}</div>
                                        <div className="text-[10px] opacity-80">
                                          {cell ? cell.gross_units : '0'}
                                        </div>
                                      </td>
                                    )
                                  })}
                                </tr>
                              )
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )
            })}

          {activeTab === 'monthly' &&
            monthlyData?.sources.map((src) => (
              <Card key={src.source_origin}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle>{src.label} — Monthly Seasonality & Overlays</CardTitle>
                      <CardDescription>
                        Overall Daily Avg: <strong>{src.overall_daily_average}</strong> units/day |
                        Surge Threshold: <strong>{src.surge_threshold}×</strong>
                      </CardDescription>
                    </div>
                    <StatusBadge variant="info">{src.currency}</StatusBadge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-6">
                  {src.coverage.is_sparse && src.coverage.warning_message && (
                    <div className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
                      {src.coverage.warning_message}
                    </div>
                  )}
                  {!src.data_span.has_data ? (
                    <EmptyState
                      title="No monthly seasonality data"
                      description={src.data_span.empty_state_reason ?? 'No matching records.'}
                    />
                  ) : (
                    <>
                      <div className="overflow-x-auto">
                        <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                          <thead className="bg-slate-50 dark:bg-slate-900">
                            <tr>
                              <th className="px-3 py-2 text-left">Month</th>
                              <th className="px-3 py-2 text-right">Gross Units (Agg.)</th>
                              <th className="px-3 py-2 text-right">Revenue ({src.currency})</th>
                              <th className="px-3 py-2 text-right">Avg Daily Units</th>
                              <th className="px-3 py-2 text-right">Seasonal Index</th>
                              <th className="px-3 py-2 text-left">Flags</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                            {src.months.map((m) => (
                              <tr key={m.month}>
                                <td className="px-3 py-2 font-medium">{m.month_name}</td>
                                <td className="px-3 py-2 text-right font-mono">{m.gross_units}</td>
                                <td className="px-3 py-2 text-right font-mono">{m.gross_revenue}</td>
                                <td className="px-3 py-2 text-right font-mono">{m.average_daily_units}</td>
                                <td className="px-3 py-2 text-right font-mono">
                                  {m.seasonal_index !== null ? `${m.seasonal_index}×` : 'N/A'}
                                </td>
                                <td className="px-3 py-2">
                                  <div className="flex gap-1">
                                    {m.is_surge && <StatusBadge variant="warning">Surge</StatusBadge>}
                                    {m.is_partial_month && <StatusBadge variant="neutral">Partial</StatusBadge>}
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      {src.yearly_overlays.length > 0 && (
                        <div>
                          <h4 className="mb-2 text-sm font-semibold">
                            Multi-Year Monthly Overlays (Avg Daily Units)
                          </h4>
                          <div className="overflow-x-auto">
                            <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                              <thead className="bg-slate-50 dark:bg-slate-900">
                                <tr>
                                  <th className="px-2 py-2 text-left">Year</th>
                                  {MONTHS.map((m) => (
                                    <th key={m} className="px-2 py-2 text-right">{m}</th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                                {src.yearly_overlays.map((yr) => (
                                  <tr key={yr.year}>
                                    <td className="px-2 py-2 font-mono font-semibold">{yr.year}</td>
                                    {yr.points.map((pt) => (
                                      <td key={pt.month} className="px-2 py-2 text-right font-mono">
                                        {pt.is_available ? (
                                          <span>
                                            {pt.average_daily_units}
                                            {pt.is_partial_month ? '*' : ''}
                                          </span>
                                        ) : (
                                          <span className="text-slate-400">Unavailable</span>
                                        )}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </CardContent>
              </Card>
            ))}

          {activeTab === 'compare' &&
            compareData?.sources.map((src) => (
              <Card key={src.source_origin}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle>{src.label} — Period B vs. Period A</CardTitle>
                    <StatusBadge variant="info">{src.currency}</StatusBadge>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                      <thead className="bg-slate-50 dark:bg-slate-900">
                        <tr>
                          <th className="px-3 py-2 text-left">Metric</th>
                          <th className="px-3 py-2 text-right">
                            Period A ({src.period_a.start_date} – {src.period_a.end_date})
                          </th>
                          <th className="px-3 py-2 text-right">
                            Period B ({src.period_b.start_date} – {src.period_b.end_date})
                          </th>
                          <th className="px-3 py-2 text-right">Delta (B − A)</th>
                          <th className="px-3 py-2 text-right">Delta %</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                        <tr>
                          <td className="px-3 py-2 font-medium">Gross Units (Aggregated)</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_a.gross_units}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_b.gross_units}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.units_delta}</td>
                          <td className="px-3 py-2 text-right font-mono">
                            {src.units_delta_pct !== null ? `${src.units_delta_pct}%` : 'N/A'}
                          </td>
                        </tr>
                        <tr>
                          <td className="px-3 py-2 font-medium">Gross Revenue ({src.currency})</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_a.gross_revenue}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_b.gross_revenue}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.revenue_delta}</td>
                          <td className="px-3 py-2 text-right font-mono">
                            {src.revenue_delta_pct !== null ? `${src.revenue_delta_pct}%` : 'N/A'}
                          </td>
                        </tr>
                        <tr>
                          <td className="px-3 py-2 font-medium">Avg Daily Units</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_a.average_daily_units}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.period_b.average_daily_units}</td>
                          <td className="px-3 py-2 text-right font-mono">{src.daily_velocity_delta}</td>
                          <td className="px-3 py-2 text-right font-mono">
                            {src.daily_velocity_delta_pct !== null
                              ? `${src.daily_velocity_delta_pct}%`
                              : 'N/A'}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            ))}
        </>
      )}
    </div>
  )
}
