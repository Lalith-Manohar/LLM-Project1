// M16 Return Intelligence: handles return intake (excess_stock restock vs defective/damaged
// write-offs), over-return cap enforcement, and return reason analytics.
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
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
import { listProducts } from '@/features/M01-ProductManagement/services/m01Api'
import type { Product } from '@/features/M01-ProductManagement/types'
import { m05Api } from '@/features/M05-OrderManagement/services/m05Api'
import type { Order } from '@/features/M05-OrderManagement/types'
import {
  createReturn,
  formatM16ApiError,
  getReturn,
  getReturnSummary,
  listReturns,
} from './services/m16Api'
import type {
  ReturnClassification,
  ReturnDisposition,
  ReturnIntelligenceSummaryResponse,
  ReturnRecord,
} from './types'

const ALLOWED_WORKSPACES = new Set(['store_manager', 'finance_staff', 'inventory_staff'])

const DISPOSITION_BADGE: Record<ReturnDisposition, { label: string; variant: 'success' | 'danger' }> = {
  restock: { label: 'Restock', variant: 'success' },
  damaged: { label: 'Damaged', variant: 'danger' },
}

function makeReturnIdemKey(ref: string): string {
  const rand =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  return `ret-${ref || 'intake'}-${rand}`
}

export function M16Page() {
  const { activeWorkspace } = useWorkspace()
  const hasAccess = ALLOWED_WORKSPACES.has(activeWorkspace)

  const [summary, setSummary] = useState<ReturnIntelligenceSummaryResponse | null>(null)
  const [returns, setReturns] = useState<ReturnRecord[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize] = useState(25)
  const [totalPages, setTotalPages] = useState(0)

  const [orderIdFilter, setOrderIdFilter] = useState('')
  const [dispositionFilter, setDispositionFilter] = useState('')
  const [classificationFilter, setClassificationFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [orders, setOrders] = useState<Order[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [detailReturn, setDetailReturn] = useState<ReturnRecord | null>(null)

  // Create Return Modal state
  const [createOpen, setCreateOpen] = useState(false)
  const [selectedOrderId, setSelectedOrderId] = useState('')
  const [saleIdInput, setSaleIdInput] = useState('')
  const [invoiceIdInput, setInvoiceIdInput] = useState('')
  const [productIdInput, setProductIdInput] = useState('')
  const [orderItemIdInput, setOrderItemIdInput] = useState('')
  const [quantityInput, setQuantityInput] = useState('1')
  const [classificationInput, setClassificationInput] =
    useState<ReturnClassification>('excess_stock')
  const [dispositionInput, setDispositionInput] = useState<ReturnDisposition>('restock')
  const [reasonInput, setReasonInput] = useState('')
  const [idemKey, setIdemKey] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [createSuccess, setCreateSuccess] = useState<ReturnRecord | null>(null)

  const productNameMap = useMemo(() => {
    const map = new Map<number, string>()
    for (const p of products) map.set(p.id, `${p.stock_code} — ${p.description}`)
    return map
  }, [products])

  const selectedOrder = useMemo(
    () => orders.find((o) => String(o.id) === selectedOrderId) ?? null,
    [orders, selectedOrderId]
  )

  const matchedOrderItem = useMemo(() => {
    if (!selectedOrder) return null
    if (orderItemIdInput) {
      return selectedOrder.items.find((i) => String(i.id) === orderItemIdInput) ?? null
    }
    if (productIdInput) {
      return selectedOrder.items.find((i) => String(i.product_id) === productIdInput) ?? null
    }
    return null
  }, [selectedOrder, orderItemIdInput, productIdInput])

  const loadReferenceData = useCallback(async () => {
    try {
      const [ordRes, prodRes] = await Promise.all([
        m05Api.listOrders({ page: 1, page_size: 100 }, activeWorkspace),
        listProducts({ page: 1, page_size: 100 }, activeWorkspace),
      ])
      setOrders(
        ordRes.items.filter(
          (o) => o.order_status === 'fulfilled' || o.order_status === 'partially_fulfilled'
        )
      )
      setProducts(prodRes.items)
    } catch {
      // Non-fatal: manual IDs remain usable
    }
  }, [activeWorkspace])

  const loadData = useCallback(async () => {
    if (!hasAccess) {
      setLoading(false)
      setError(null)
      return
    }
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError('Date From cannot be after Date To.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    const parsedOrder = orderIdFilter.trim() ? Number(orderIdFilter.trim()) : undefined
    try {
      const [listRes, sumRes] = await Promise.all([
        listReturns(
          {
            page,
            page_size: pageSize,
            order_id: parsedOrder && Number.isInteger(parsedOrder) && parsedOrder > 0 ? parsedOrder : undefined,
            disposition: (dispositionFilter || undefined) as ReturnDisposition | undefined,
            return_classification: (classificationFilter || undefined) as
              | ReturnClassification
              | undefined,
            date_from: dateFrom || undefined,
            date_to: dateTo || undefined,
          },
          activeWorkspace
        ),
        getReturnSummary(activeWorkspace),
      ])
      setReturns(listRes.items)
      setTotal(listRes.total)
      setTotalPages(listRes.total_pages)
      setSummary(sumRes)
    } catch (err) {
      setError(formatM16ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [
    hasAccess,
    page,
    pageSize,
    orderIdFilter,
    dispositionFilter,
    classificationFilter,
    dateFrom,
    dateTo,
    activeWorkspace,
  ])

  useEffect(() => {
    void loadReferenceData()
  }, [loadReferenceData])

  useEffect(() => {
    void loadData()
  }, [loadData])

  function handleOpenCreate() {
    setCreateError(null)
    setCreateSuccess(null)
    setIdemKey(null)
    setReasonInput('')
    setQuantityInput('1')
    setClassificationInput('excess_stock')
    setDispositionInput('restock')
    setCreateOpen(true)
  }

  function handleOrderSelect(orderIdStr: string) {
    setSelectedOrderId(orderIdStr)
    setIdemKey(null)
    const found = orders.find((o) => String(o.id) === orderIdStr)
    if (found && found.items.length > 0) {
      setProductIdInput(String(found.items[0].product_id))
      setOrderItemIdInput(String(found.items[0].id))
    } else {
      setOrderItemIdInput('')
    }
  }

  function handleClassificationChange(val: ReturnClassification) {
    setClassificationInput(val)
    setIdemKey(null)
    if (val === 'defective' || val === 'damaged') {
      setDispositionInput('damaged')
    }
  }

  async function handleCreateSubmit(e: FormEvent) {
    e.preventDefault()
    setCreateError(null)
    setCreateSuccess(null)

    const oid = selectedOrderId.trim() ? Number(selectedOrderId.trim()) : null
    const sid = saleIdInput.trim() ? Number(saleIdInput.trim()) : null
    const iid = invoiceIdInput.trim() ? Number(invoiceIdInput.trim()) : null
    const pid = Number(productIdInput)
    const qtyNum = Number(quantityInput)

    if (!oid && !sid && !iid) {
      setCreateError('Select an Order or provide a Sale ID / Invoice ID.')
      return
    }
    if (!Number.isInteger(pid) || pid <= 0) {
      setCreateError('Please select or enter a valid Product ID.')
      return
    }
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      setCreateError('Return quantity must be positive.')
      return
    }
    if (!reasonInput.trim()) {
      setCreateError('Return reason is required.')
      return
    }
    if (
      (classificationInput === 'defective' || classificationInput === 'damaged') &&
      dispositionInput !== 'damaged'
    ) {
      setCreateError('Defective or damaged returns must use disposition "damaged".')
      return
    }

    const activeKey = idemKey ?? makeReturnIdemKey(String(oid ?? sid ?? iid))
    if (!idemKey) setIdemKey(activeKey)

    setSubmitting(true)
    try {
      const created = await createReturn(
        {
          order_id: oid,
          sale_id: sid,
          invoice_id: iid,
          idempotency_key: activeKey,
          items: [
            {
              order_item_id: orderItemIdInput ? Number(orderItemIdInput) : null,
              product_id: pid,
              quantity: quantityInput.trim(),
              return_classification: classificationInput,
              disposition: dispositionInput,
              reason: reasonInput.trim(),
            },
          ],
        },
        activeWorkspace
      )
      setCreateSuccess(created)
      setIdemKey(null)
      void loadData()
    } catch (err) {
      setCreateError(formatM16ApiError(err).message)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleOpenDetail(ret: ReturnRecord) {
    setDetailReturn(ret)
    try {
      const fresh = await getReturn(ret.id, activeWorkspace)
      setDetailReturn(fresh)
    } catch {
      // Keep row snapshot if refresh fails
    }
  }

  function handleClearFilters() {
    setOrderIdFilter('')
    setDispositionFilter('')
    setClassificationFilter('')
    setDateFrom('')
    setDateTo('')
    setPage(1)
  }

  const columns: TableColumn<ReturnRecord>[] = [
    {
      key: 'return_number',
      header: 'Return #',
      render: (row) => (
        <div>
          <div className="font-mono font-semibold">{row.return_number}</div>
          <div className="text-xs text-slate-500">{row.created_at}</div>
        </div>
      ),
    },
    {
      key: 'parent',
      header: 'Reference',
      render: (row) => (
        <span className="font-mono text-xs">
          {row.order_id ? `Order #${row.order_id}` : row.sale_id ? `Sale #${row.sale_id}` : `Inv #${row.invoice_id}`}
        </span>
      ),
    },
    {
      key: 'disposition',
      header: 'Dispositions',
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {row.items.map((item) => {
            const b = DISPOSITION_BADGE[item.disposition]
            return (
              <StatusBadge key={item.id} variant={b.variant}>
                {b.label} ({item.quantity})
              </StatusBadge>
            )
          })}
        </div>
      ),
    },
    {
      key: 'total_refund_amount',
      header: 'Refund',
      render: (row) => (
        <span className="font-mono font-medium">
          {row.currency_code} {row.total_refund_amount}
        </span>
      ),
    },
    {
      key: 'return_status',
      header: 'Status',
      render: (row) => <StatusBadge variant="success">{row.return_status}</StatusBadge>,
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <Button type="button" size="sm" variant="secondary" onClick={() => void handleOpenDetail(row)}>
          Details
        </Button>
      ),
    },
  ]

  if (!hasAccess) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="M16 — Return Intelligence"
          description="Customer return intake, restock/damaged disposition, and DDR-06 demand adjustments."
        />
        <Card>
          <CardContent className="py-8 text-sm text-amber-800 dark:text-amber-200">
            Access restricted: switch to <strong>Store Manager (Admin)</strong>,{' '}
            <strong>Finance Staff</strong>, or <strong>Inventory Staff</strong> to manage returns.
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="M16 — Return Intelligence"
        description="Customer return intake (excess_stock vs. defective/damaged), over-return capping, and atomic restock."
        actions={
          <Button type="button" onClick={handleOpenCreate}>
            + Create Return
          </Button>
        }
      />

      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Returns</div>
              <div className="font-mono text-xl font-semibold">{summary.total_returns}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Returned Units</div>
              <div className="font-mono text-xl font-semibold">{summary.total_returned_units}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Restocked Units</div>
              <div className="font-mono text-xl font-semibold text-emerald-600">
                {summary.restocked_units}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Damaged Units</div>
              <div className="font-mono text-xl font-semibold text-rose-600">
                {summary.damaged_units}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Refund ({summary.currency_code})</div>
              <div className="font-mono text-xl font-semibold">{summary.total_refund_amount}</div>
            </CardContent>
          </Card>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Returns History</CardTitle>
          <CardDescription>Filter by order ID, disposition, classification, or date range.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-6">
            <Input
              label="Order ID"
              aria-label="Filter Order ID"
              placeholder="e.g. 12"
              value={orderIdFilter}
              onChange={(e) => {
                setOrderIdFilter(e.target.value)
                setPage(1)
              }}
            />
            <Select
              label="Disposition"
              aria-label="Filter Disposition"
              value={dispositionFilter}
              onChange={(e) => {
                setDispositionFilter(e.target.value)
                setPage(1)
              }}
              options={[
                { value: '', label: 'All' },
                { value: 'restock', label: 'Restock' },
                { value: 'damaged', label: 'Damaged' },
              ]}
            />
            <Select
              label="Classification"
              aria-label="Filter Classification"
              value={classificationFilter}
              onChange={(e) => {
                setClassificationFilter(e.target.value)
                setPage(1)
              }}
              options={[
                { value: '', label: 'All' },
                { value: 'excess_stock', label: 'Excess Stock' },
                { value: 'defective', label: 'Defective' },
                { value: 'damaged', label: 'Damaged' },
                { value: 'other', label: 'Other' },
              ]}
            />
            <Input
              label="Date From"
              aria-label="Date From"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value)
                setPage(1)
              }}
            />
            <Input
              label="Date To"
              aria-label="Date To"
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value)
                setPage(1)
              }}
            />
            <div className="flex items-end">
              <Button type="button" variant="secondary" onClick={handleClearFilters}>
                Clear Filters
              </Button>
            </div>
          </div>

          {loading ? (
            <div className="flex justify-center py-10">
              <LoadingSpinner label="Loading returns..." />
            </div>
          ) : error ? (
            <ErrorState message={error} onRetry={() => void loadData()} />
          ) : returns.length === 0 ? (
            <EmptyState
              title="No returns found"
              description="Adjust your filters or record a new customer return."
            />
          ) : (
            <>
              <Table columns={columns} data={returns} getRowKey={(row) => row.id} />
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>
                  Page {page} of {Math.max(1, totalPages)} ({total} total)
                </span>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Customer Return">
        <form onSubmit={handleCreateSubmit} className="space-y-3">
          {createError && (
            <div className="rounded border border-red-300 bg-red-50 p-2.5 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
              {createError}
            </div>
          )}
          {createSuccess && (
            <div className="rounded border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
              Return <strong>{createSuccess.return_number}</strong> completed. Refund:{' '}
              <strong>
                {createSuccess.currency_code} {createSuccess.total_refund_amount}
              </strong>
              .
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select
              label="Fulfilled Order"
              aria-label="Fulfilled Order"
              value={selectedOrderId}
              onChange={(e) => handleOrderSelect(e.target.value)}
              options={[
                { value: '', label: 'Select order or enter IDs...' },
                ...orders.map((o) => ({
                  value: String(o.id),
                  label: `${o.order_number} (#${o.id})`,
                })),
              ]}
            />
            <Input
              label="Sale ID (optional)"
              aria-label="Sale ID"
              value={saleIdInput}
              onChange={(e) => {
                setSaleIdInput(e.target.value)
                setIdemKey(null)
              }}
            />
            <Input
              label="Invoice ID (optional)"
              aria-label="Invoice ID"
              value={invoiceIdInput}
              onChange={(e) => {
                setInvoiceIdInput(e.target.value)
                setIdemKey(null)
              }}
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {selectedOrder && selectedOrder.items.length > 0 ? (
              <Select
                label="Order Line Item"
                aria-label="Order Line Item"
                value={orderItemIdInput}
                onChange={(e) => {
                  const oi = selectedOrder.items.find((i) => String(i.id) === e.target.value)
                  setOrderItemIdInput(e.target.value)
                  if (oi) setProductIdInput(String(oi.product_id))
                  setIdemKey(null)
                }}
                options={selectedOrder.items.map((oi) => ({
                  value: String(oi.id),
                  label: `${productNameMap.get(oi.product_id) ?? `Product #${oi.product_id}`} (Fulfilled: ${oi.fulfilled_quantity} @ ${oi.unit_price})`,
                }))}
              />
            ) : (
              <Select
                label="Product"
                aria-label="Return Product"
                value={productIdInput}
                onChange={(e) => {
                  setProductIdInput(e.target.value)
                  setIdemKey(null)
                }}
                options={[
                  { value: '', label: 'Select product...' },
                  ...products.map((p) => ({
                    value: String(p.id),
                    label: `${p.stock_code} — ${p.description}`,
                  })),
                ]}
              />
            )}
            <Input
              label="Return Quantity"
              aria-label="Return Quantity"
              value={quantityInput}
              onChange={(e) => {
                setQuantityInput(e.target.value)
                setIdemKey(null)
              }}
            />
          </div>

          {matchedOrderItem && (
            <div className="rounded bg-slate-50 p-2 text-xs text-slate-600 dark:bg-slate-900 dark:text-slate-300">
              Original Unit Price: <strong>{matchedOrderItem.unit_price}</strong> | Estimated Line
              Refund:{' '}
              <strong>
                {(Number(quantityInput || 0) * Number(matchedOrderItem.unit_price)).toFixed(2)}
              </strong>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Select
              label="Classification (DDR-06)"
              aria-label="Return Classification"
              value={classificationInput}
              onChange={(e) => handleClassificationChange(e.target.value as ReturnClassification)}
              options={[
                { value: 'excess_stock', label: 'Excess Stock' },
                { value: 'defective', label: 'Defective' },
                { value: 'damaged', label: 'Damaged' },
                { value: 'other', label: 'Other' },
              ]}
            />
            <Select
              label="Warehouse Disposition"
              aria-label="Warehouse Disposition"
              value={dispositionInput}
              disabled={classificationInput === 'defective' || classificationInput === 'damaged'}
              onChange={(e) => {
                setDispositionInput(e.target.value as ReturnDisposition)
                setIdemKey(null)
              }}
              options={[
                { value: 'restock', label: 'Restock (Sellable Inventory)' },
                { value: 'damaged', label: 'Damaged (No Sellable Restock)' },
              ]}
            />
          </div>

          <Input
            label="Reason (mandatory)"
            aria-label="Return Reason"
            value={reasonInput}
            onChange={(e) => {
              setReasonInput(e.target.value)
              setIdemKey(null)
            }}
            placeholder="Describe why the item is being returned..."
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
              Close
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? 'Submitting...' : 'Submit Return'}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={detailReturn !== null}
        onClose={() => setDetailReturn(null)}
        title={detailReturn ? `Return ${detailReturn.return_number}` : 'Return Details'}
      >
        {detailReturn && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
              <div>
                Status: <strong>{detailReturn.return_status}</strong> | Total Refund:{' '}
                <strong className="font-mono">
                  {detailReturn.currency_code} {detailReturn.total_refund_amount}
                </strong>
              </div>
              <div className="font-mono text-slate-500">
                {detailReturn.order_id && `Order #${detailReturn.order_id} `}
                {detailReturn.sale_id && `Sale #${detailReturn.sale_id} `}
                {detailReturn.invoice_id && `Invoice #${detailReturn.invoice_id}`}
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                <thead className="bg-slate-50 dark:bg-slate-900">
                  <tr>
                    <th className="px-2 py-1.5 text-left">Product</th>
                    <th className="px-2 py-1.5 text-right">Qty</th>
                    <th className="px-2 py-1.5 text-right">Unit Price</th>
                    <th className="px-2 py-1.5 text-right">Refund</th>
                    <th className="px-2 py-1.5 text-left">Class / Disposition</th>
                    <th className="px-2 py-1.5 text-left">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {detailReturn.items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-2 py-1.5">
                        {productNameMap.get(item.product_id) ?? `Product #${item.product_id}`}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono">{item.quantity}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{item.unit_price}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{item.line_refund}</td>
                      <td className="px-2 py-1.5">
                        {item.return_classification} / {item.disposition}
                      </td>
                      <td className="px-2 py-1.5">{item.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
