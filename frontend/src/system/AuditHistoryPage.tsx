import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, History, RefreshCw } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ApiError } from '@/services/api/client'
import { reportsApi } from '@/services/reportsApi'
import type { ReportPreviewResponse } from '@/types/sys04'

const PAGE_SIZE = 25

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export function AuditHistoryPage() {
  const { activeWorkspace } = useWorkspace()
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [page, setPage] = useState(0)
  const [data, setData] = useState<ReportPreviewResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadAuditLogs = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true)
      setError(null)
      try {
        const res = await reportsApi.previewReport(
          {
            report_type: 'audit',
            start_date: startDate || undefined,
            end_date: endDate || undefined,
            limit: PAGE_SIZE,
            offset: page * PAGE_SIZE,
          },
          activeWorkspace,
          signal,
        )
        setData(res)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        setData(null)
        if (err instanceof ApiError && err.status === 403) {
          setError(
            `Access denied (403): Workspace '${activeWorkspace}' does not have permission to view centralized audit logs. Switch to Store Manager (Admin).`,
          )
        } else {
          setError(err instanceof ApiError ? err.message : 'Failed to load audit history.')
        }
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [activeWorkspace, endDate, page, startDate],
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadAuditLogs(controller.signal)
    return () => controller.abort()
  }, [loadAuditLogs])

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-02 — Centralized History & Audit"
        description="Cross-module immutable audit timeline (audit_logs) with workspace attribution and secret redaction."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'History & Audit' },
        ]}
        actions={
          <StatusBadge variant="success">
            {data ? `${data.total} Events` : 'Live'}
          </StatusBadge>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="audit-start-date" className="block text-xs font-medium text-slate-600">
                Start Date
              </label>
              <input
                id="audit-start-date"
                type="date"
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value)
                  setPage(0)
                }}
                className="mt-1 rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="audit-end-date" className="block text-xs font-medium text-slate-600">
                End Date
              </label>
              <input
                id="audit-end-date"
                type="date"
                value={endDate}
                onChange={(e) => {
                  setEndDate(e.target.value)
                  setPage(0)
                }}
                className="mt-1 rounded-md border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => void loadAuditLogs()}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>

          {error && (
            <div className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading && !data ? (
            <p className="text-sm text-slate-500">Loading audit history...</p>
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              icon={<History className="h-5 w-5" />}
              title="No audit events found"
              description="No audit_logs entries match the selected date range."
            />
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span>
                  Page {page + 1} of {totalPages} ({data.total} total)
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={loading || page <= 0}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={loading || (page + 1) >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                    <tr>
                      {data.columns.map((col) => (
                        <th key={col} className="px-3 py-2">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white text-slate-700">
                    {data.items.map((row, idx) => (
                      <tr key={String(row.id ?? idx)}>
                        {data.columns.map((col) => (
                          <td key={col} className="max-w-xs truncate px-3 py-2">
                            {formatCell(row[col])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
