import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Download, FileSpreadsheet, Printer, RefreshCw } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ApiError } from '@/services/api/client'
import { reportsApi } from '@/services/reportsApi'
import type { ExportFormat, ReportPreviewResponse, ReportType } from '@/types/sys04'

const PAGE_SIZE = 25

const REPORT_TYPES: { value: ReportType; label: string }[] = [
  { value: 'sales', label: 'Sales Report' },
  { value: 'inventory', label: 'Inventory Report' },
  { value: 'movements', label: 'Stock Movements Report' },
  { value: 'procurement', label: 'Procurement Report' },
  { value: 'forecasts', label: 'Forecasts Report' },
  { value: 'returns', label: 'Returns Report' },
  { value: 'finance', label: 'Finance Report' },
  { value: 'shipping', label: 'Shipping Report' },
  { value: 'audit', label: 'Audit History Report' },
]

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

// SYS-04 Reports & Export: previews paginated domain reports (enforcing workspace 403
// boundaries on the server) and triggers formula-safe CSV, JSON, or print exports.
export function ReportsExportsPage() {
  const { activeWorkspace } = useWorkspace()

  const [reportType, setReportType] = useState<ReportType>('inventory')
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [sourceOrigin, setSourceOrigin] = useState<string>('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [stockCode, setStockCode] = useState<string>('')
  const [page, setPage] = useState<number>(0)

  const [data, setData] = useState<ReportPreviewResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState<ExportFormat | null>(null)
  const [exportMessage, setExportMessage] = useState<string | null>(null)

  const filterParams = useMemo(
    () => ({
      report_type: reportType,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      source_origin: sourceOrigin || undefined,
      status: statusFilter.trim() || undefined,
      stock_code: stockCode.trim() || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [reportType, startDate, endDate, sourceOrigin, statusFilter, stockCode, page],
  )

  const loadPreview = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true)
      setError(null)
      try {
        const res = await reportsApi.previewReport(filterParams, activeWorkspace, signal)
        setData(res)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        setData(null)
        if (err instanceof ApiError && err.status === 403) {
          setError(
            `Access denied (403): Your active workspace (${activeWorkspace}) does not have permission to view '${reportType}' reports.`,
          )
        } else {
          setError(err instanceof ApiError ? err.message : 'Failed to load report preview.')
        }
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [filterParams, activeWorkspace, reportType],
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadPreview(controller.signal)
    return () => controller.abort()
  }, [loadPreview])

  const handleExport = async (format: ExportFormat) => {
    setExporting(format)
    setError(null)
    setExportMessage(null)
    try {
      const { blob, filename } = await reportsApi.exportReport(
        filterParams,
        format,
        activeWorkspace,
      )
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
      setExportMessage(`Exported ${filename}.`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setError(
          `Access denied (403): Your active workspace (${activeWorkspace}) cannot export '${reportType}' reports.`,
        )
      } else {
        setError(err instanceof ApiError ? err.message : 'Export failed.')
      }
    } finally {
      setExporting(null)
    }
  }

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-04 — Reports & Exports"
        description="Paginated data previews, printable views, and formula-safe CSV/JSON exports."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'Reports & Exports' },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge variant="info">{reportType}</StatusBadge>
            <button
              type="button"
              onClick={() => void handleExport('csv')}
              disabled={exporting !== null}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting === 'csv' ? 'Exporting CSV...' : 'Export CSV'}
            </button>
            <button
              type="button"
              onClick={() => void handleExport('json')}
              disabled={exporting !== null}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting === 'json' ? 'Exporting JSON...' : 'Export JSON'}
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Printer className="h-3.5 w-3.5" />
              Print Report
            </button>
          </div>
        }
      />

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
          <div>
            <label htmlFor="sys04-type" className="block text-xs font-medium text-slate-700">
              Report Type
            </label>
            <select
              id="sys04-type"
              aria-label="Report Type"
              value={reportType}
              onChange={(e) => {
                setReportType(e.target.value as ReportType)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.value} value={rt.value}>
                  {rt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="sys04-start" className="block text-xs font-medium text-slate-700">
              Start Date
            </label>
            <input
              id="sys04-start"
              aria-label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="sys04-end" className="block text-xs font-medium text-slate-700">
              End Date
            </label>
            <input
              id="sys04-end"
              aria-label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => {
                setEndDate(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="sys04-source" className="block text-xs font-medium text-slate-700">
              Source Origin
            </label>
            <select
              id="sys04-source"
              aria-label="Source Origin"
              value={sourceOrigin}
              onChange={(e) => {
                setSourceOrigin(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="">All Sources</option>
              <option value="operational">operational</option>
              <option value="uci_historical">uci_historical</option>
            </select>
          </div>

          <div>
            <label htmlFor="sys04-status" className="block text-xs font-medium text-slate-700">
              Status
            </label>
            <input
              id="sys04-status"
              aria-label="Status"
              type="text"
              placeholder="Optional status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div>
            <label htmlFor="sys04-sku" className="block text-xs font-medium text-slate-700">
              Stock Code
            </label>
            <input
              id="sys04-sku"
              aria-label="Stock Code"
              type="text"
              placeholder="e.g. SKU-100"
              value={stockCode}
              onChange={(e) => {
                setStockCode(e.target.value)
                setPage(0)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={() => {
                setStartDate('')
                setEndDate('')
                setSourceOrigin('')
                setStatusFilter('')
                setStockCode('')
                setPage(0)
              }}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset Filters
            </button>
          </div>
        </div>
      </div>

      {exportMessage && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900"
        >
          {exportMessage}
        </div>
      )}

      {loading && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600"
        >
          <RefreshCw className="h-4 w-4 animate-spin text-indigo-600" />
          Loading report preview...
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

      {!loading && !error && data && (
        <Card>
          <CardContent>
            {data.items.length === 0 ? (
              <EmptyState
                icon={<FileSpreadsheet className="h-5 w-5" />}
                title="No matching rows"
                description="No records match the selected report type and filters."
              />
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 text-left text-slate-600">
                      <tr>
                        {data.columns.map((col) => (
                          <th key={col} className="px-3 py-2 font-mono">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.items.map((row, idx) => (
                        <tr key={idx}>
                          {data.columns.map((col) => (
                            <td key={col} className="px-3 py-2 whitespace-nowrap">
                              {formatCell(row[col])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
                  <span>
                    Page {page + 1} of {totalPages} ({data.total} total)
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page === 0}
                      onClick={() => setPage((p) => Math.max(0, p - 1))}
                      className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={page + 1 >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                      className="rounded border border-slate-300 px-3 py-1 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
