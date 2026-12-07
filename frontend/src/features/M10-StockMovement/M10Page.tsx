// M10 Stock Movement Tracking: shows the read-only physical inventory movement ledger
// (sales, receipts, reversals, returns) with search, date filters, and detail inspection.
import { useCallback, useEffect, useRef, useState } from 'react'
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
  Modal,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { parseEntityContext } from '@/utils/contextualNavigation'
import type { WorkspaceId } from '@/types/workspace'
import { formatM10ApiError, listMovements, listProductMovements } from './services/m10Api'
import type {
  MovementItem,
  MovementRefType,
  MovementSortBy,
  MovementType,
  SortDir,
} from './types'

const MOVEMENT_BADGE_MAP: Record<
  MovementType,
  { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' | 'info' }
> = {
  purchase_receipt: { label: 'Purchase Receipt', variant: 'success' },
  return_restock: { label: 'Return Restock', variant: 'success' },
  fulfillment_reversal: { label: 'Fulfillment Reversal', variant: 'info' },
  adjustment: { label: 'Adjustment', variant: 'warning' },
  sale_fulfillment: { label: 'Sale Fulfillment', variant: 'neutral' },
  damaged: { label: 'Damaged', variant: 'danger' },
}

function toUtcIso(dateInput: string, endOfDay: boolean): string | undefined {
  const trimmed = dateInput.trim()
  if (!trimmed) return undefined
  if (trimmed.includes('T')) return trimmed.endsWith('Z') ? trimmed : `${trimmed}Z`
  return endOfDay ? `${trimmed}T23:59:59Z` : `${trimmed}T00:00:00Z`
}

export function M10Page() {
  const { activeWorkspace } = useWorkspace()
  const [searchParams] = useSearchParams()
  const entityCtx = parseEntityContext(searchParams)
  const initialProdScope =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.entityId
      ? {
          id: Number(entityCtx.entityId),
          label: entityCtx.sku
            ? `${entityCtx.sku} (#${entityCtx.entityId})`
            : `Product #${entityCtx.entityId}`,
        }
      : null

  const [items, setItems] = useState<MovementItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [totalPages, setTotalPages] = useState(0)

  const [scopedProduct, setScopedProduct] = useState<{ id: number; label: string } | null>(initialProdScope)
  const [productIdFilter, setProductIdFilter] = useState(
    initialProdScope ? String(initialProdScope.id) : ''
  )
  const hadContextRef = useRef(Boolean(initialProdScope))

  useEffect(() => {
    if (entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.entityId) {
      hadContextRef.current = true
      const nextId = Number(entityCtx.entityId)
      const nextLabel = entityCtx.sku
        ? `${entityCtx.sku} (#${entityCtx.entityId})`
        : `Product #${entityCtx.entityId}`
      setScopedProduct({ id: nextId, label: nextLabel })
      setProductIdFilter(entityCtx.entityId)
      setPage(1)
    } else if (hadContextRef.current) {
      hadContextRef.current = false
      setScopedProduct(null)
      setProductIdFilter('')
      setPage(1)
    }
  }, [entityCtx?.valid, entityCtx?.entityType, entityCtx?.entityId, entityCtx?.sku])
  const [movementType, setMovementType] = useState('')
  const [referenceType, setReferenceType] = useState('')
  const [referenceIdFilter, setReferenceIdFilter] = useState('')
  const [workspaceFilter, setWorkspaceFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [sortBy, setSortBy] = useState<MovementSortBy>('created_at')
  const [sortDir, setSortDir] = useState<SortDir>('desc')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [detailItem, setDetailItem] = useState<MovementItem | null>(null)

  const fetchMovements = useCallback(async () => {
    setLoading(true)
    setError(null)
    const parsedProdId = productIdFilter.trim() ? Number(productIdFilter.trim()) : undefined
    const parsedRefId = referenceIdFilter.trim() ? Number(referenceIdFilter.trim()) : undefined
    const params = {
      page,
      page_size: pageSize,
      product_id: parsedProdId && Number.isInteger(parsedProdId) && parsedProdId > 0 ? parsedProdId : undefined,
      movement_type: (movementType || undefined) as MovementType | undefined,
      reference_type: (referenceType || undefined) as MovementRefType | undefined,
      reference_id: parsedRefId && Number.isInteger(parsedRefId) && parsedRefId > 0 ? parsedRefId : undefined,
      selected_workspace: (workspaceFilter || undefined) as WorkspaceId | undefined,
      date_from: toUtcIso(dateFrom, false),
      date_to: toUtcIso(dateTo, true),
      sort_by: sortBy,
      sort_dir: sortDir,
    }
    try {
      const res = scopedProduct
        ? await listProductMovements(scopedProduct.id, params, activeWorkspace)
        : await listMovements(params, activeWorkspace)
      setItems(res.items)
      setTotal(res.total)
      setTotalPages(res.total_pages)
    } catch (err) {
      setError(formatM10ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [
    page,
    pageSize,
    scopedProduct,
    productIdFilter,
    movementType,
    referenceType,
    referenceIdFilter,
    workspaceFilter,
    dateFrom,
    dateTo,
    sortBy,
    sortDir,
    activeWorkspace,
  ])

  useEffect(() => {
    void fetchMovements()
  }, [fetchMovements])

  function handleClearFilters() {
    setScopedProduct(null)
    setProductIdFilter('')
    setMovementType('')
    setReferenceType('')
    setReferenceIdFilter('')
    setWorkspaceFilter('')
    setDateFrom('')
    setDateTo('')
    setSortBy('created_at')
    setSortDir('desc')
    setPage(1)
  }

  const columns: TableColumn<MovementItem>[] = [
    {
      key: 'stock_code',
      header: 'Product',
      render: (row) => (
        <div>
          <div className="font-mono font-medium">{row.stock_code}</div>
          <div className="text-xs text-slate-500">{row.product_description}</div>
        </div>
      ),
    },
    {
      key: 'movement_type',
      header: 'Type',
      render: (row) => {
        const badge = MOVEMENT_BADGE_MAP[row.movement_type] ?? {
          label: row.movement_type,
          variant: 'neutral' as const,
        }
        return <StatusBadge variant={badge.variant}>{badge.label}</StatusBadge>
      },
    },
    {
      key: 'reference_type',
      header: 'Reference',
      render: (row) => (
        <span className="text-xs">
          {row.reference_type}
          {row.reference_id !== null ? ` #${row.reference_id}` : ''}
        </span>
      ),
    },
    { key: 'previous_quantity', header: 'Prev Qty', render: (row) => row.previous_quantity },
    {
      key: 'quantity_delta',
      header: 'Delta',
      render: (row) => {
        const isNeg = row.quantity_delta.startsWith('-')
        return (
          <span className={isNeg ? 'font-medium text-rose-600 dark:text-rose-400' : 'font-medium text-emerald-600 dark:text-emerald-400'}>
            {isNeg ? row.quantity_delta : `+${row.quantity_delta}`}
          </span>
        )
      },
    },
    { key: 'resulting_quantity', header: 'Resulting', render: (row) => row.resulting_quantity },
    {
      key: 'reason',
      header: 'Reason',
      render: (row) => row.reason || '—',
    },
    {
      key: 'provenance',
      header: 'Workspace / Source',
      render: (row) => (
        <div className="text-xs">
          <div>{row.selected_workspace ?? '—'}</div>
          <div className="text-slate-500">
            {row.action_source}
            {row.operator_ref ? ` · ${row.operator_ref}` : ''}
          </div>
        </div>
      ),
    },
    {
      key: 'created_at',
      header: 'Timestamp',
      render: (row) => <span className="text-xs">{row.created_at}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="flex gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => setDetailItem(row)}>
            Details
          </Button>
          {!scopedProduct && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setScopedProduct({ id: row.product_id, label: `${row.stock_code} — ${row.product_description}` })
                setPage(1)
              }}
            >
              Product History
            </Button>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stock Movement Tracking"
        description="Read-only append-only physical stock movement ledger across adjustments, receipts, and fulfillments."
      />

      {scopedProduct && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-4 py-4">
            <div>
              <CardTitle className="text-base">Product Movement History: {scopedProduct.label}</CardTitle>
              <CardDescription>
                Showing ledger entries scoped to product #{scopedProduct.id}.
              </CardDescription>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setScopedProduct(null)
                setPage(1)
              }}
            >
              Back to Global Ledger
            </Button>
          </CardHeader>
        </Card>
      )}

      <Card>
        <CardContent className="pt-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {!scopedProduct && (
              <Input
                label="Product ID"
                type="number"
                min={1}
                placeholder="Filter by product ID..."
                value={productIdFilter}
                onChange={(e) => {
                  setProductIdFilter(e.target.value)
                  setPage(1)
                }}
              />
            )}
            <Select
              label="Movement Type"
              value={movementType}
              onChange={(e) => {
                setMovementType(e.target.value)
                setPage(1)
              }}
              options={[
                { value: '', label: 'All Types' },
                { value: 'adjustment', label: 'Adjustment' },
                { value: 'purchase_receipt', label: 'Purchase Receipt' },
                { value: 'sale_fulfillment', label: 'Sale Fulfillment' },
                { value: 'return_restock', label: 'Return Restock' },
                { value: 'damaged', label: 'Damaged' },
                { value: 'fulfillment_reversal', label: 'Fulfillment Reversal' },
              ]}
            />
            <Select
              label="Reference Type"
              value={referenceType}
              onChange={(e) => {
                setReferenceType(e.target.value)
                setPage(1)
              }}
              options={[
                { value: '', label: 'All References' },
                { value: 'manual', label: 'Manual' },
                { value: 'purchase_order', label: 'Purchase Order' },
                { value: 'order', label: 'Order' },
                { value: 'order_fulfillment', label: 'Order Fulfillment' },
                { value: 'return', label: 'Return' },
                { value: 'onboarding', label: 'Onboarding' },
              ]}
            />
            <Input
              label="Reference ID"
              type="number"
              min={1}
              placeholder="e.g. 101"
              value={referenceIdFilter}
              onChange={(e) => {
                setReferenceIdFilter(e.target.value)
                setPage(1)
              }}
            />
            <Select
              label="Workspace"
              value={workspaceFilter}
              onChange={(e) => {
                setWorkspaceFilter(e.target.value)
                setPage(1)
              }}
              options={[
                { value: '', label: 'All Workspaces' },
                { value: 'store_manager', label: 'Store Manager' },
                { value: 'inventory_staff', label: 'Inventory Staff' },
                { value: 'purchase_manager', label: 'Purchase Manager' },
                { value: 'finance_staff', label: 'Finance Staff' },
              ]}
            />
            <Input
              label="Date From (UTC)"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value)
                setPage(1)
              }}
            />
            <Input
              label="Date To (UTC)"
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value)
                setPage(1)
              }}
            />
            <Select
              label="Sort By"
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value as MovementSortBy)
                setPage(1)
              }}
              options={[
                { value: 'created_at', label: 'Timestamp' },
                { value: 'id', label: 'Movement ID' },
                { value: 'stock_code', label: 'SKU' },
                { value: 'movement_type', label: 'Movement Type' },
                { value: 'quantity_delta', label: 'Quantity Delta' },
                { value: 'resulting_quantity', label: 'Resulting Quantity' },
              ]}
            />
            <Select
              label="Order"
              value={sortDir}
              onChange={(e) => {
                setSortDir(e.target.value as SortDir)
                setPage(1)
              }}
              options={[
                { value: 'desc', label: 'Descending' },
                { value: 'asc', label: 'Ascending' },
              ]}
            />
            <Select
              label="Page Size"
              value={String(pageSize)}
              onChange={(e) => {
                setPageSize(Number(e.target.value))
                setPage(1)
              }}
              options={[
                { value: '10', label: '10 per page' },
                { value: '25', label: '25 per page' },
                { value: '50', label: '50 per page' },
                { value: '100', label: '100 per page' },
              ]}
            />
          </div>

          <div className="mt-4 flex items-center justify-between">
            <span className="text-sm text-slate-600 dark:text-slate-300">
              Total movements: <strong>{total}</strong>
            </span>
            <Button type="button" variant="outline" size="sm" onClick={handleClearFilters}>
              Clear Filters
            </Button>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <div className="flex justify-center py-12">
          <LoadingSpinner label="Loading stock movements..." />
        </div>
      ) : error ? (
        <ErrorState message={error} onRetry={() => void fetchMovements()} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No stock movements found"
          description="No ledger records match the selected filters."
        />
      ) : (
        <Card>
          <CardContent className="pt-6">
            <Table columns={columns} data={items} getRowKey={(row) => String(row.id)} />
            <div className="mt-4 flex items-center justify-between text-sm text-slate-600 dark:text-slate-300">
              <span>
                Page {page} of {Math.max(1, totalPages)} ({total} movements)
              </span>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      <Modal
        open={detailItem !== null}
        onClose={() => setDetailItem(null)}
        title={detailItem ? `Movement #${detailItem.id} — ${detailItem.stock_code}` : 'Movement Details'}
      >
        {detailItem && (
          <div className="space-y-4 text-sm">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/60">
              <div className="text-xs font-medium text-slate-500">Balance Chain</div>
              <div className="mt-1 font-mono text-base font-semibold">
                {detailItem.previous_quantity} + ({detailItem.quantity_delta}) = {detailItem.resulting_quantity}
              </div>
            </div>
            <dl className="grid grid-cols-2 gap-3">
              <div>
                <dt className="text-xs text-slate-500">Product</dt>
                <dd className="font-medium">
                  {detailItem.stock_code} — {detailItem.product_description}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Movement Type</dt>
                <dd className="font-medium">{detailItem.movement_type}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Reference</dt>
                <dd>
                  {detailItem.reference_type}
                  {detailItem.reference_id !== null ? ` #${detailItem.reference_id}` : ''}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Workspace</dt>
                <dd>{detailItem.selected_workspace ?? '—'}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Action Source / Operator</dt>
                <dd>
                  {detailItem.action_source}
                  {detailItem.operator_ref ? ` (${detailItem.operator_ref})` : ''}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Timestamp (UTC)</dt>
                <dd>{detailItem.created_at}</dd>
              </div>
              <div className="col-span-2">
                <dt className="text-xs text-slate-500">Reason</dt>
                <dd>{detailItem.reason ?? '—'}</dd>
              </div>
            </dl>
          </div>
        )}
      </Modal>
    </div>
  )
}
