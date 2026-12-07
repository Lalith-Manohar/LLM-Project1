// M13 Price & Revenue Intelligence: provides read-only price-quantity correlation,
// distribution bands, and revenue contribution analytics without automated price markdowns.
import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, BarChart3, Info, RefreshCw, TrendingUp } from 'lucide-react'
import { ApiError } from '@/services/api/client'
import { useOptionalEntityContext } from '@/utils/contextualNavigation'
import { m13Api } from '@/services/m13Api'
import type {
  M13CategoryOption,
  M13CurrencyCode,
  M13FilterParams,
  M13Granularity,
  M13SourceOrigin,
  PriceCorrelationResponse,
  PriceDistributionResponse,
  RevenueContributionResponse,
} from '@/types/m13'

function formatMoney(
  value: string | number | null | undefined,
  currency: M13CurrencyCode,
): string {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  const symbol = currency === 'INR' ? '₹' : '£'
  return `${symbol}${num.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function formatNumber(
  value: string | number | null | undefined,
  decimals = 2,
): string {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  return num.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

export function M13Page() {
  const entityCtx = useOptionalEntityContext()
  const initialContextSku =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku ? entityCtx.sku : ''

  const [sourceOrigin, setSourceOrigin] = useState<M13SourceOrigin>('operational')
  const [categoryId, setCategoryId] = useState<string>('')
  const [stockCode, setStockCode] = useState<string>(initialContextSku)

  useEffect(() => {
    if (entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku) {
      setStockCode(entityCtx.sku)
    }
  }, [entityCtx?.valid, entityCtx?.entityType, entityCtx?.entityId, entityCtx?.sku])
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [minPrice, setMinPrice] = useState<string>('')
  const [maxPrice, setMaxPrice] = useState<string>('')
  const [granularity, setGranularity] = useState<M13Granularity>('month')

  const [categories, setCategories] = useState<M13CategoryOption[]>([])
  const [distData, setDistData] = useState<PriceDistributionResponse | null>(null)
  const [corrData, setCorrData] = useState<PriceCorrelationResponse | null>(null)
  const [revData, setRevData] = useState<RevenueContributionResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    m13Api.listCategories().then((list) => {
      if (active) setCategories(list)
    })
    return () => {
      active = false
    }
  }, [])

  const clientValidationError = useMemo(() => {
    if (startDate && endDate && startDate > endDate) {
      return 'Start date cannot be later than end date.'
    }
    if (minPrice !== '' && Number(minPrice) < 0) {
      return 'Minimum price cannot be negative.'
    }
    if (maxPrice !== '' && Number(maxPrice) < 0) {
      return 'Maximum price cannot be negative.'
    }
    if (minPrice !== '' && maxPrice !== '' && Number(minPrice) > Number(maxPrice)) {
      return 'Minimum price cannot exceed maximum price.'
    }
    return null
  }, [startDate, endDate, minPrice, maxPrice])

  const filterParams: M13FilterParams = useMemo(
    () => ({
      source_origin: sourceOrigin,
      category_id:
        sourceOrigin === 'operational' && categoryId ? Number(categoryId) : undefined,
      stock_code: stockCode.trim() || undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      min_price: minPrice || undefined,
      max_price: maxPrice || undefined,
    }),
    [sourceOrigin, categoryId, stockCode, startDate, endDate, minPrice, maxPrice],
  )

  useEffect(() => {
    if (clientValidationError) {
      setError(clientValidationError)
      setLoading(false)
      return
    }

    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      setLoading(true)
      setError(null)
      try {
        const [dist, corr, rev] = await Promise.all([
          m13Api.getPriceDistribution(filterParams, controller.signal),
          m13Api.getPriceCorrelation(filterParams, controller.signal),
          m13Api.getRevenueContribution(
            { ...filterParams, granularity },
            controller.signal,
          ),
        ])
        setDistData(dist)
        setCorrData(corr)
        setRevData(rev)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        if (err instanceof ApiError) {
          setError(err.message)
        } else {
          setError('Failed to load M13 Price & Revenue Intelligence.')
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      }
    }, 200)

    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [filterParams, granularity, clientValidationError])

  const activeCurrency: M13CurrencyCode =
    revData?.filters.currency_code ??
    distData?.filters.currency_code ??
    (sourceOrigin === 'operational' ? 'INR' : 'GBP')

  const maxBandCount = useMemo(() => {
    const counts = distData?.price_bands.map((b) => b.line_count) ?? []
    return Math.max(1, ...counts)
  }, [distData])

  const maxTrendRevenue = useMemo(() => {
    const vals = revData?.revenue_trend.map((t) => Number(t.gross_revenue) || 0) ?? []
    return Math.max(1, ...vals)
  }, [revData])

  const scatterCoords = useMemo(() => {
    const pts = corrData?.scatter_sample ?? []
    if (pts.length === 0) return null
    const prices = pts.map((p) => Number(p.unit_price))
    const qtys = pts.map((p) => Number(p.quantity))
    const minX = Math.min(...prices)
    const maxX = Math.max(...prices)
    const minY = Math.min(...qtys)
    const maxY = Math.max(...qtys)
    return pts.map((p) => {
      const px = Number(p.unit_price)
      const qy = Number(p.quantity)
      const x = maxX === minX ? 160 : 24 + ((px - minX) / (maxX - minX)) * 272
      const y = maxY === minY ? 80 : 140 - ((qy - minY) / (maxY - minY)) * 120
      return { ...p, x, y }
    })
  }, [corrData])

  const handleResetFilters = () => {
    setCategoryId('')
    setStockCode('')
    setStartDate('')
    setEndDate('')
    setMinPrice('')
    setMaxPrice('')
  }

  return (
    <div className="space-y-6 p-6">
      {/* Header & Source Provenance */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            M13 — Price &amp; Revenue Intelligence
          </h1>
          <p className="text-sm text-slate-600">
            Read-only price distribution, quantity-price association, and SKU revenue reconciliation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            data-testid="m13-source-badge"
            className="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-800"
          >
            Source: {sourceOrigin === 'operational' ? 'Operational (INR)' : 'UCI Historical (GBP)'}
          </span>
        </div>
      </div>

      {/* EXCL-04 Observational Disclaimer */}
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
        <div>
          <span className="font-semibold">Observational Analytics Only (EXCL-04): </span>
          {revData?.disclaimer ??
            distData?.disclaimer ??
            'Price-quantity correlation and price intelligence are descriptive and non-causal. NEXORA does not perform autonomous dynamic pricing or automated markdowns.'}
        </div>
      </div>

      {/* Filter Bar (M13-06) */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
          <div>
            <label htmlFor="m13-source" className="block text-xs font-medium text-slate-700">
              Data Source
            </label>
            <select
              id="m13-source"
              aria-label="Data Source"
              value={sourceOrigin}
              onChange={(e) => {
                const next = e.target.value as M13SourceOrigin
                setSourceOrigin(next)
                if (next === 'uci_historical') setCategoryId('')
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="operational">Operational (INR)</option>
              <option value="uci_historical">UCI Historical (GBP)</option>
            </select>
          </div>

          <div>
            <label htmlFor="m13-category" className="block text-xs font-medium text-slate-700">
              Category
            </label>
            <select
              id="m13-category"
              aria-label="Category"
              value={categoryId}
              disabled={sourceOrigin === 'uci_historical'}
              onChange={(e) => setCategoryId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm disabled:bg-slate-100"
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="m13-sku" className="block text-xs font-medium text-slate-700">
              Stock Code
            </label>
            <input
              id="m13-sku"
              aria-label="Stock Code"
              type="text"
              placeholder="e.g. SKU-100"
              value={stockCode}
              onChange={(e) => setStockCode(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m13-start-date" className="block text-xs font-medium text-slate-700">
              Start Date
            </label>
            <input
              id="m13-start-date"
              aria-label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m13-end-date" className="block text-xs font-medium text-slate-700">
              End Date
            </label>
            <input
              id="m13-end-date"
              aria-label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m13-min-price" className="block text-xs font-medium text-slate-700">
              Min Price ({activeCurrency})
            </label>
            <input
              id="m13-min-price"
              aria-label="Min Price"
              type="number"
              min="0"
              step="0.01"
              value={minPrice}
              onChange={(e) => setMinPrice(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="m13-max-price" className="block text-xs font-medium text-slate-700">
              Max Price ({activeCurrency})
            </label>
            <div className="mt-1 flex gap-1.5">
              <input
                id="m13-max-price"
                aria-label="Max Price"
                type="number"
                min="0"
                step="0.01"
                value={maxPrice}
                onChange={(e) => setMaxPrice(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
              />
              <button
                type="button"
                onClick={handleResetFilters}
                className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Reset
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Loading & Error States */}
      {loading && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600"
        >
          <RefreshCw className="h-4 w-4 animate-spin text-indigo-600" />
          Loading Price &amp; Revenue Intelligence...
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Summary KPI Cards */}
      {!loading && !error && revData && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium text-slate-500">
                Total Gross Revenue ({activeCurrency})
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {formatMoney(revData.summary.total_gross_revenue, activeCurrency)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Positive standard sales ({revData.summary.sku_count} SKUs)
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium text-slate-500">
                Total Net Revenue ({activeCurrency})
              </p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">
                {formatMoney(revData.summary.total_net_revenue, activeCurrency)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Returns: {formatMoney(revData.summary.total_allocated_return_deductions, activeCurrency)}
                {Number(revData.summary.total_unallocated_credit_notes) > 0 &&
                  ` · Unallocated Credits: ${formatMoney(revData.summary.total_unallocated_credit_notes, activeCurrency)}`}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium text-slate-500">
                Median Unit Price ({activeCurrency})
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {formatMoney(distData?.distribution.median_price, activeCurrency)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Samples: {distData?.distribution.sample_count ?? 0} (Excluded ≤0:{' '}
                {distData?.distribution.excluded_invalid_price_count ?? 0})
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-medium text-slate-500">
                Quantity-Price Correlation (r)
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {corrData?.pearson_r !== null && corrData?.pearson_r !== undefined
                  ? formatNumber(corrData.pearson_r, 4)
                  : 'Unavailable'}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Status:{' '}
                {corrData?.correlation_status === 'zero_variance'
                  ? 'Zero variance'
                  : corrData?.correlation_status === 'insufficient_data'
                    ? 'Insufficient data'
                    : 'Descriptive Pearson r'}
              </p>
            </div>
          </div>

          {/* Unallocated Credit Note Notice */}
          {Number(revData.summary.total_unallocated_credit_notes) > 0 && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900">
              <span className="font-semibold">Partially Reconciled SKUs: </span>
              Invoice-level credit notes totaling{' '}
              {formatMoney(revData.summary.total_unallocated_credit_notes, activeCurrency)} lack
              item-level SKU allocation. Affected SKU net revenues are marked{' '}
              <span className="font-mono">partially_reconciled</span> rather than arbitrarily
              allocated, while aggregate net revenue includes the full deduction.
            </div>
          )}

          {/* Empty State */}
          {!revData.has_data && !distData?.has_data && (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-8 text-center text-sm text-slate-600">
              {revData.empty_state_reason ||
                distData?.empty_state_reason ||
                'No matching price or revenue records found for the selected filters.'}
            </div>
          )}

          {/* Distribution & Correlation Grid */}
          {(distData?.has_data || corrData?.has_data) && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* M13-01 Unit Price Distribution */}
              <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <BarChart3 className="h-4 w-4 text-indigo-600" />
                    Unit Price Distribution ({activeCurrency})
                  </h2>
                </div>
                {distData?.has_data ? (
                  <>
                    <div className="mb-4 grid grid-cols-3 gap-2 rounded bg-slate-50 p-2.5 text-xs sm:grid-cols-6">
                      <div>
                        <span className="text-slate-500">Min</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.min_price, activeCurrency)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">P25</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.p25_price, activeCurrency)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Median</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.median_price, activeCurrency)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Mean</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.mean_price, activeCurrency)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">P75</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.p75_price, activeCurrency)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-500">Max</span>
                        <div className="font-semibold">
                          {formatMoney(distData.distribution.max_price, activeCurrency)}
                        </div>
                      </div>
                    </div>
                    <div className="space-y-2">
                      {distData.price_bands.map((band) => (
                        <div key={band.band_label} className="text-xs">
                          <div className="mb-0.5 flex justify-between text-slate-700">
                            <span>{band.band_label}</span>
                            <span>
                              {band.line_count} lines · {formatNumber(band.total_units, 0)} units
                            </span>
                          </div>
                          <div className="h-2.5 w-full overflow-hidden rounded bg-slate-100">
                            <div
                              className="h-full rounded bg-indigo-500"
                              style={{ width: `${(band.line_count / maxBandCount) * 100}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <p className="text-xs text-slate-500">No valid price distribution data.</p>
                )}
              </div>

              {/* M13-02 Quantity-Price Correlation Scatter */}
              <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <TrendingUp className="h-4 w-4 text-indigo-600" />
                    Quantity-Price Association ({activeCurrency})
                  </h2>
                  <span className="text-xs text-slate-500">
                    n = {corrData?.sample_count ?? 0}
                  </span>
                </div>
                {scatterCoords ? (
                  <svg
                    viewBox="0 0 320 160"
                    className="h-44 w-full rounded border border-slate-100 bg-slate-50"
                    role="img"
                    aria-label="Quantity versus unit price scatter plot"
                  >
                    <line x1="20" y1="145" x2="305" y2="145" stroke="#cbd5e1" strokeWidth="1" />
                    <line x1="20" y1="15" x2="20" y2="145" stroke="#cbd5e1" strokeWidth="1" />
                    {scatterCoords.map((pt, idx) => (
                      <circle
                        key={`${pt.stock_code}-${idx}`}
                        cx={pt.x}
                        cy={pt.y}
                        r="3.5"
                        fill="#4f46e5"
                        fillOpacity="0.7"
                      >
                        <title>
                          {`${pt.stock_code}: Price ${pt.unit_price} ${activeCurrency}, Qty ${pt.quantity}`}
                        </title>
                      </circle>
                    ))}
                  </svg>
                ) : (
                  <p className="text-xs text-slate-500">
                    No scatter points available for correlation analysis.
                  </p>
                )}
              </div>
            </div>
          )}

          {/* M13-04 Revenue Trend */}
          {revData.has_data && (
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Revenue Trend Analysis ({activeCurrency})
                </h2>
                <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs">
                  {(['day', 'week', 'month'] as M13Granularity[]).map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => setGranularity(g)}
                      className={`rounded px-2.5 py-1 capitalize ${
                        granularity === g
                          ? 'bg-indigo-600 font-semibold text-white'
                          : 'text-slate-700 hover:bg-slate-100'
                      }`}
                    >
                      {g}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                {revData.revenue_trend.map((pt) => {
                  const grossVal = Number(pt.gross_revenue) || 0
                  const netVal = Math.max(0, Number(pt.net_revenue) || 0)
                  return (
                    <div key={pt.period} className="text-xs">
                      <div className="mb-0.5 flex justify-between text-slate-700">
                        <span className="font-medium">{pt.period}</span>
                        <span>
                          Gross: {formatMoney(pt.gross_revenue, activeCurrency)} · Net:{' '}
                          {formatMoney(pt.net_revenue, activeCurrency)}
                        </span>
                      </div>
                      <div className="space-y-1">
                        <div className="h-2 w-full overflow-hidden rounded bg-slate-100">
                          <div
                            className="h-full bg-indigo-500"
                            style={{ width: `${(grossVal / maxTrendRevenue) * 100}%` }}
                          />
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded bg-slate-100">
                          <div
                            className="h-full bg-emerald-500"
                            style={{ width: `${(netVal / maxTrendRevenue) * 100}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* M13-03 Revenue by SKU & Pareto Table */}
          {revData.sku_revenues.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Revenue by SKU &amp; Pareto Contribution ({activeCurrency})
              </h2>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left text-slate-600">
                    <tr>
                      <th className="px-3 py-2">SKU</th>
                      <th className="px-3 py-2">Description</th>
                      <th className="px-3 py-2 text-right">Gross Revenue</th>
                      <th className="px-3 py-2 text-right">Returns</th>
                      <th className="px-3 py-2 text-right">Net Revenue</th>
                      <th className="px-3 py-2 text-right">Units</th>
                      <th className="px-3 py-2 text-right">Share %</th>
                      <th className="px-3 py-2 text-right">Pareto %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {revData.sku_revenues.map((row) => (
                      <tr key={row.stock_code}>
                        <td className="px-3 py-2 font-mono font-medium text-slate-900">
                          {row.stock_code}
                        </td>
                        <td className="px-3 py-2 text-slate-700">{row.description}</td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(row.gross_revenue, activeCurrency)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(row.return_deduction, activeCurrency)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {row.net_revenue !== null ? (
                            formatMoney(row.net_revenue, activeCurrency)
                          ) : (
                            <span
                              title="Affected by unallocated invoice-level credit note"
                              className="inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800"
                            >
                              Partially reconciled
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right">{formatNumber(row.units_sold, 0)}</td>
                        <td className="px-3 py-2 text-right">
                          {formatNumber(row.revenue_share_pct, 2)}%
                        </td>
                        <td className="px-3 py-2 text-right font-semibold">
                          {formatNumber(row.cumulative_pareto_pct, 2)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* M13-07 Comparative Price Analysis */}
          {corrData && corrData.comparative_pricing.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Comparative Price Analysis ({activeCurrency})
              </h2>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left text-slate-600">
                    <tr>
                      <th className="px-3 py-2">SKU</th>
                      <th className="px-3 py-2 text-right">Catalog Price</th>
                      <th className="px-3 py-2 text-right">Avg Realized</th>
                      <th className="px-3 py-2 text-right">Latest PO Cost</th>
                      <th className="px-3 py-2 text-right">vs Catalog %</th>
                      <th className="px-3 py-2 text-right">Margin vs PO %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {corrData.comparative_pricing.map((row) => (
                      <tr key={row.stock_code}>
                        <td className="px-3 py-2 font-mono font-medium">{row.stock_code}</td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(row.catalog_unit_price, activeCurrency)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {formatMoney(row.avg_realized_unit_price, activeCurrency)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {row.latest_po_unit_cost !== null
                            ? formatMoney(row.latest_po_unit_cost, activeCurrency)
                            : 'No PO'}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {row.realized_vs_catalog_diff_pct !== null
                            ? `${formatNumber(row.realized_vs_catalog_diff_pct, 2)}%`
                            : '—'}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {row.realized_margin_vs_po_pct !== null
                            ? `${formatNumber(row.realized_margin_vs_po_pct, 2)}%`
                            : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* M13-05 Price History & M13-08 Anomaly Indicators */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Product Price History ({activeCurrency})
              </h2>
              {distData && distData.price_history.length > 0 ? (
                <div className="max-h-64 overflow-y-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 text-left text-slate-600">
                      <tr>
                        <th className="px-2 py-1.5">Date</th>
                        <th className="px-2 py-1.5">SKU</th>
                        <th className="px-2 py-1.5 text-right">Realized</th>
                        <th className="px-2 py-1.5 text-right">Catalog</th>
                        <th className="px-2 py-1.5 text-right">Qty</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {distData.price_history.map((pt, idx) => (
                        <tr key={`${pt.stock_code}-${pt.observation_date}-${idx}`}>
                          <td className="px-2 py-1.5">{pt.observation_date}</td>
                          <td className="px-2 py-1.5 font-mono">{pt.stock_code}</td>
                          <td className="px-2 py-1.5 text-right">
                            {formatMoney(pt.realized_unit_price, activeCurrency)}
                          </td>
                          <td className="px-2 py-1.5 text-right">
                            {formatMoney(pt.catalog_unit_price, activeCurrency)}
                          </td>
                          <td className="px-2 py-1.5 text-right">{formatNumber(pt.quantity, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-slate-500">No price history observations.</p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Read-Only Price Anomaly Indicators (M13-08)
              </h2>
              {distData && distData.anomaly_indicators.length > 0 ? (
                <ul className="space-y-2 text-xs">
                  {distData.anomaly_indicators.map((ind, idx) => (
                    <li
                      key={`${ind.stock_code}-${ind.indicator_type}-${idx}`}
                      className="rounded border border-slate-200 bg-slate-50 p-2.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold text-slate-900">
                          {ind.stock_code} · {ind.indicator_type}
                        </span>
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-semibold text-amber-800">
                          {ind.severity}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-700">{ind.threshold_rule}</p>
                      <p className="mt-0.5 text-slate-500">
                        Date: {ind.observation_date} · Observed:{' '}
                        {formatMoney(ind.observed_unit_price, activeCurrency)} · Baseline:{' '}
                        {formatMoney(ind.baseline_unit_price, activeCurrency)}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-500">No price anomaly indicators detected.</p>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
