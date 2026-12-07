import { useCallback, useEffect, useState } from 'react'
import { History, Info, RefreshCw, ShieldAlert } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  PageHeader,
  StatusBadge,
  TableBody,
  TableCell,
  TableElement as Table,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import {
  fetchAuditLogs,
  fetchAuditOutbox,
  type AuditLogItem,
  type AuditLogListResponse,
  type AuditOutboxItem,
  type AuditOutboxListResponse,
} from '@/services/api/audit'
import { ApiError } from '@/services/api/client'

const PAGE_SIZE = 25

function formatError(err: unknown): string {
  if (err instanceof ApiError) {
    return typeof err.detail === 'string' ? err.detail : err.message
  }
  return err instanceof Error ? err.message : 'Failed to load SYS-02 audit records.'
}

function outcomeVariant(outcome: string): 'success' | 'danger' | 'warning' | 'neutral' {
  if (outcome === 'SUCCESS') return 'success'
  if (outcome === 'FAILED' || outcome === 'ROLLED_BACK') return 'danger'
  if (outcome === 'PARTIAL') return 'warning'
  return 'neutral'
}

function outboxVariant(status: string): 'success' | 'warning' | 'danger' | 'info' | 'neutral' {
  if (status === 'delivered') return 'success'
  if (status === 'pending') return 'info'
  if (status === 'retrying') return 'warning'
  if (status === 'dead_letter') return 'danger'
  return 'neutral'
}

// SYS-02 Centralized History & Audit: displays immutable Tier 1 audit_logs and Tier 2
// audit_outbox delivery diagnostics with module, action, outcome, and correlation filters.
export function AuditHistoryPage() {
  const { activeWorkspace } = useWorkspace()
  const isStoreManager = activeWorkspace === 'store_manager'

  const [activeTab, setActiveTab] = useState<'logs' | 'outbox'>('logs')

  // Audit logs state
  const [moduleFilter, setModuleFilter] = useState('')
  const [actionFilter, setActionFilter] = useState('')
  const [outcomeFilter, setOutcomeFilter] = useState('')
  const [tierFilter, setTierFilter] = useState('')
  const [corrFilter, setCorrFilter] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [logsOffset, setLogsOffset] = useState(0)
  const [logsData, setLogsData] = useState<AuditLogListResponse | null>(null)
  const [logsLoading, setLogsLoading] = useState(false)
  const [logsError, setLogsError] = useState<string | null>(null)
  const [selectedLog, setSelectedLog] = useState<AuditLogItem | null>(null)

  // Outbox state
  const [outboxStatusFilter, setOutboxStatusFilter] = useState('')
  const [outboxCorrFilter, setOutboxCorrFilter] = useState('')
  const [outboxOffset, setOutboxOffset] = useState(0)
  const [outboxData, setOutboxData] = useState<AuditOutboxListResponse | null>(null)
  const [outboxLoading, setOutboxLoading] = useState(false)
  const [outboxError, setOutboxError] = useState<string | null>(null)
  const [selectedOutbox, setSelectedOutbox] = useState<AuditOutboxItem | null>(null)

  const loadLogs = useCallback(async () => {
    if (!isStoreManager) return
    setLogsLoading(true)
    setLogsError(null)
    try {
      const resp = await fetchAuditLogs(
        {
          module: moduleFilter,
          action: actionFilter,
          outcome: outcomeFilter,
          audit_tier: tierFilter,
          correlation_id: corrFilter,
          start_date: startDate,
          end_date: endDate,
          limit: PAGE_SIZE,
          offset: logsOffset,
        },
        activeWorkspace
      )
      setLogsData(resp)
    } catch (err) {
      setLogsError(formatError(err))
    } finally {
      setLogsLoading(false)
    }
  }, [
    isStoreManager,
    activeWorkspace,
    moduleFilter,
    actionFilter,
    outcomeFilter,
    tierFilter,
    corrFilter,
    startDate,
    endDate,
    logsOffset,
  ])

  const loadOutbox = useCallback(async () => {
    if (!isStoreManager) return
    setOutboxLoading(true)
    setOutboxError(null)
    try {
      const resp = await fetchAuditOutbox(
        {
          status: outboxStatusFilter,
          correlation_id: outboxCorrFilter,
          limit: PAGE_SIZE,
          offset: outboxOffset,
        },
        activeWorkspace
      )
      setOutboxData(resp)
    } catch (err) {
      setOutboxError(formatError(err))
    } finally {
      setOutboxLoading(false)
    }
  }, [isStoreManager, activeWorkspace, outboxStatusFilter, outboxCorrFilter, outboxOffset])

  useEffect(() => {
    if (activeTab === 'logs') {
      void loadLogs()
    } else {
      void loadOutbox()
    }
  }, [activeTab, loadLogs, loadOutbox])

  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-02 — Centralized History & Audit"
        description="Cross-module immutable audit timeline and Tier 2 outbox diagnostics."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'History & Audit' },
        ]}
        actions={<StatusBadge variant="info">Read-Only Immutable Ledger</StatusBadge>}
      />

      {!isStoreManager ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              icon={<ShieldAlert className="h-5 w-5 text-amber-600" />}
              title="Store Manager (Admin) workspace required"
              description="Cross-module audit_logs and Tier 2 audit_outbox inspection are restricted to the Store Manager (Admin) workspace context."
            />
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="flex items-start gap-2 rounded-md border border-blue-200 bg-blue-50/70 px-3 py-2 text-xs text-blue-900 dark:border-blue-800/60 dark:bg-blue-950/40 dark:text-blue-200">
            <Info className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              {logsData?.coverage_notice ??
                'Records instrumented Tier 1 (fail-closed) and delivered Tier 2 (outbox) governance events. Uninstrumented actions are not captured here.'}
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Button
                variant={activeTab === 'logs' ? 'primary' : 'outline'}
                size="sm"
                onClick={() => setActiveTab('logs')}
              >
                Audit Logs (audit_logs)
              </Button>
              <Button
                variant={activeTab === 'outbox' ? 'primary' : 'outline'}
                size="sm"
                onClick={() => setActiveTab('outbox')}
              >
                Tier 2 Outbox (audit_outbox)
              </Button>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => (activeTab === 'logs' ? void loadLogs() : void loadOutbox())}
              disabled={logsLoading || outboxLoading}
            >
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>

          {activeTab === 'logs' ? (
            <Card>
              <CardHeader>
                <CardTitle>Immutable Audit Ledger</CardTitle>
                <CardDescription>
                  Sensitive fields inside before/after snapshots are redacted by the backend before display.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-7">
                  <Input
                    aria-label="Filter by module"
                    placeholder="Module (e.g. M09)"
                    value={moduleFilter}
                    onChange={(e) => {
                      setModuleFilter(e.target.value)
                      setLogsOffset(0)
                    }}
                  />
                  <Input
                    aria-label="Filter by action"
                    placeholder="Action"
                    value={actionFilter}
                    onChange={(e) => {
                      setActionFilter(e.target.value)
                      setLogsOffset(0)
                    }}
                  />
                  <select
                    aria-label="Filter by outcome"
                    className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    value={outcomeFilter}
                    onChange={(e) => {
                      setOutcomeFilter(e.target.value)
                      setLogsOffset(0)
                    }}
                  >
                    <option value="">All Outcomes</option>
                    <option value="SUCCESS">SUCCESS</option>
                    <option value="FAILED">FAILED</option>
                    <option value="ROLLED_BACK">ROLLED_BACK</option>
                    <option value="PARTIAL">PARTIAL</option>
                  </select>
                  <select
                    aria-label="Filter by audit tier"
                    className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    value={tierFilter}
                    onChange={(e) => {
                      setTierFilter(e.target.value)
                      setLogsOffset(0)
                    }}
                  >
                    <option value="">All Tiers</option>
                    <option value="TIER_1_FAIL_CLOSED">TIER_1_FAIL_CLOSED</option>
                    <option value="TIER_2_OUTBOX_RESILIENT">TIER_2_OUTBOX_RESILIENT</option>
                  </select>
                  <Input
                    aria-label="Filter by correlation ID"
                    placeholder="Correlation ID"
                    value={corrFilter}
                    onChange={(e) => {
                      setCorrFilter(e.target.value)
                      setLogsOffset(0)
                    }}
                  />
                  <Input
                    aria-label="Start date"
                    type="date"
                    value={startDate}
                    onChange={(e) => {
                      setStartDate(e.target.value)
                      setLogsOffset(0)
                    }}
                  />
                  <Input
                    aria-label="End date"
                    type="date"
                    value={endDate}
                    onChange={(e) => {
                      setEndDate(e.target.value)
                      setLogsOffset(0)
                    }}
                  />
                </div>

                {logsError && (
                  <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                    {logsError}
                  </div>
                )}

                {logsLoading ? (
                  <div className="py-8 text-center text-sm text-slate-500">Loading audit logs...</div>
                ) : !logsData || logsData.items.length === 0 ? (
                  <EmptyState
                    icon={<History className="h-5 w-5" />}
                    title="No audit events found"
                    description="No audit_logs rows matched the selected filters."
                  />
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Timestamp</TableHead>
                            <TableHead>Module</TableHead>
                            <TableHead>Action</TableHead>
                            <TableHead>Entity</TableHead>
                            <TableHead>Tier</TableHead>
                            <TableHead>Outcome</TableHead>
                            <TableHead>Actor / Workspace</TableHead>
                            <TableHead>Details</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {logsData.items.map((item) => (
                            <TableRow key={item.id}>
                              <TableCell className="font-mono text-xs">{item.timestamp}</TableCell>
                              <TableCell className="font-medium">{item.module}</TableCell>
                              <TableCell className="font-mono text-xs">{item.action}</TableCell>
                              <TableCell className="text-xs">
                                {item.entity_type}
                                {item.entity_id ? ` #${item.entity_id}` : ''}
                              </TableCell>
                              <TableCell className="text-xs">{item.audit_tier}</TableCell>
                              <TableCell>
                                <StatusBadge variant={outcomeVariant(item.outcome)}>{item.outcome}</StatusBadge>
                              </TableCell>
                              <TableCell className="text-xs">
                                {item.operator_ref || item.action_source}
                                {item.selected_workspace ? ` (${item.selected_workspace})` : ''}
                              </TableCell>
                              <TableCell>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  onClick={() => setSelectedLog(selectedLog?.id === item.id ? null : item)}
                                >
                                  {selectedLog?.id === item.id ? 'Hide' : 'Inspect'}
                                </Button>
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </div>

                    {selectedLog && (
                      <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-2 dark:border-slate-800 dark:bg-slate-900/70">
                        <div className="font-semibold text-slate-800 dark:text-slate-100">
                          Audit #{selectedLog.id} — {selectedLog.module}.{selectedLog.action} (Correlation:{' '}
                          <span className="font-mono">{selectedLog.correlation_id}</span>)
                        </div>
                        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                          <div>
                            <div className="font-medium text-slate-600 dark:text-slate-300">Before Values</div>
                            <pre className="mt-1 overflow-x-auto rounded bg-white p-2 border border-slate-200 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100">
                              {JSON.stringify(selectedLog.before_values, null, 2)}
                            </pre>
                          </div>
                          <div>
                            <div className="font-medium text-slate-600 dark:text-slate-300">After Values</div>
                            <pre className="mt-1 overflow-x-auto rounded bg-white p-2 border border-slate-200 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100">
                              {JSON.stringify(selectedLog.after_values, null, 2)}
                            </pre>
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="flex items-center justify-between text-xs text-slate-600">
                      <span>
                        Showing {logsOffset + 1}–{Math.min(logsOffset + logsData.items.length, logsData.total)} of{' '}
                        {logsData.total}
                      </span>
                      <div className="flex gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={logsOffset === 0}
                          onClick={() => setLogsOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                        >
                          Previous
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={logsOffset + PAGE_SIZE >= logsData.total}
                          onClick={() => setLogsOffset((prev) => prev + PAGE_SIZE)}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Tier 2 Durable Audit Outbox</CardTitle>
                <CardDescription>
                  {outboxData?.manual_replay_notice ??
                    'Manual dead-letter replay is disabled until server-side authentication and authorization are implemented.'}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {outboxData && (
                  <div className="flex flex-wrap gap-2">
                    <Badge variant="outline">Pending: {outboxData.status_counts.pending}</Badge>
                    <Badge variant="outline">Retrying: {outboxData.status_counts.retrying}</Badge>
                    <Badge variant="outline">Delivered: {outboxData.status_counts.delivered}</Badge>
                    <Badge variant="outline">Dead Letter: {outboxData.status_counts.dead_letter}</Badge>
                  </div>
                )}

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <select
                    aria-label="Filter outbox by status"
                    className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                    value={outboxStatusFilter}
                    onChange={(e) => {
                      setOutboxStatusFilter(e.target.value)
                      setOutboxOffset(0)
                    }}
                  >
                    <option value="">All Statuses</option>
                    <option value="pending">pending</option>
                    <option value="retrying">retrying</option>
                    <option value="delivered">delivered</option>
                    <option value="dead_letter">dead_letter</option>
                  </select>
                  <Input
                    aria-label="Filter outbox by correlation ID"
                    placeholder="Correlation ID"
                    value={outboxCorrFilter}
                    onChange={(e) => {
                      setOutboxCorrFilter(e.target.value)
                      setOutboxOffset(0)
                    }}
                  />
                </div>

                {outboxError && (
                  <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                    {outboxError}
                  </div>
                )}

                {outboxLoading ? (
                  <div className="py-8 text-center text-sm text-slate-500">Loading outbox entries...</div>
                ) : !outboxData || outboxData.items.length === 0 ? (
                  <EmptyState
                    icon={<History className="h-5 w-5" />}
                    title="No outbox entries found"
                    description="No audit_outbox rows matched the selected filters."
                  />
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>ID</TableHead>
                            <TableHead>Status</TableHead>
                            <TableHead>Retries</TableHead>
                            <TableHead>Correlation ID</TableHead>
                            <TableHead>Created At</TableHead>
                            <TableHead>Last Error</TableHead>
                            <TableHead>Payload</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {outboxData.items.map((row) => (
                            <TableRow key={row.id}>
                              <TableCell className="font-mono text-xs">#{row.id}</TableCell>
                              <TableCell>
                                <StatusBadge variant={outboxVariant(row.status)}>{row.status}</StatusBadge>
                              </TableCell>
                              <TableCell className="text-xs">
                                {row.retry_count}/{row.max_retries}
                              </TableCell>
                              <TableCell className="font-mono text-xs">{row.correlation_id}</TableCell>
                              <TableCell className="font-mono text-xs">{row.created_at}</TableCell>
                              <TableCell className="max-w-xs truncate text-xs text-red-700">
                                {row.last_error || '—'}
                              </TableCell>
                              <TableCell>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  onClick={() => setSelectedOutbox(selectedOutbox?.id === row.id ? null : row)}
                                >
                                  {selectedOutbox?.id === row.id ? 'Hide' : 'Inspect'}
                                </Button>
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </div>

                    {selectedOutbox && (
                      <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-1 dark:border-slate-800 dark:bg-slate-900/70">
                        <div className="font-semibold text-slate-800 dark:text-slate-100">
                          Outbox #{selectedOutbox.id} — Idempotency Key:{' '}
                          <span className="font-mono">{selectedOutbox.idempotency_key}</span>
                        </div>
                        <pre className="overflow-x-auto rounded bg-white p-2 border border-slate-200 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100">
                          {JSON.stringify(selectedOutbox.payload, null, 2)}
                        </pre>
                      </div>
                    )}

                    <div className="flex items-center justify-between text-xs text-slate-600">
                      <span>
                        Showing {outboxOffset + 1}–{Math.min(outboxOffset + outboxData.items.length, outboxData.total)} of{' '}
                        {outboxData.total}
                      </span>
                      <div className="flex gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={outboxOffset === 0}
                          onClick={() => setOutboxOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                        >
                          Previous
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={outboxOffset + PAGE_SIZE >= outboxData.total}
                          onClick={() => setOutboxOffset((prev) => prev + PAGE_SIZE)}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
