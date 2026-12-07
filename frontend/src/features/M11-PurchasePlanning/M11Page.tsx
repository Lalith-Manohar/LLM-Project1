// M11 Purchase Planning Simulator & POs: lets authorized roles run what-if procurement
// simulations, draft purchase orders, follow tiered approval rules, and record goods receipts.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  LoadingSpinner,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { parseEntityContext } from '@/utils/contextualNavigation'
import { listProducts } from '@/features/M01-ProductManagement/services/m01Api'
import type { Product } from '@/features/M01-ProductManagement/types'
import { m02Api } from '@/features/M02-SupplierManagement/services/m02Api'
import type { Supplier } from '@/features/M02-SupplierManagement/types'
import {
  PO_STATUS_BADGE,
  PurchaseOrderDetailModal,
} from './components/PurchaseOrderDetailModal'
import { PurchaseOrderFormModal } from './components/PurchaseOrderFormModal'
import { ProcurementSettingsPanel } from './components/ProcurementSettingsPanel'
import { SimulatorPanel } from './components/SimulatorPanel'
import {
  formatM11ApiError,
  getPurchaseOrder,
  listPurchaseOrders,
} from './services/m11Api'
import type { POStatus, PurchaseOrder } from './types'

type M11Tab = 'orders' | 'simulator' | 'settings'

interface M11LocationState {
  tab?: M11Tab
  prefill?: {
    product_id: number
    stock_code: string
    recommended_order_qty: number
    supplier_id?: number | null
    horizon_days?: number
  }
}

export function M11Page() {
  const { activeWorkspace } = useWorkspace()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const entityCtx = parseEntityContext(searchParams)
  const contextProductId =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.entityId
      ? Number(entityCtx.entityId)
      : null
  const locationState = (location.state as M11LocationState | null) ?? null

  const [activeTab, setActiveTab] = useState<M11Tab>(
    locationState?.tab === 'simulator' || contextProductId !== null ? 'simulator' : 'orders'
  )
  const [orders, setOrders] = useState<PurchaseOrder[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize] = useState(25)
  const [totalPages, setTotalPages] = useState(0)

  const [statusFilter, setStatusFilter] = useState('')
  const [supplierFilter, setSupplierFilter] = useState('')
  const [splitOnlyFilter, setSplitOnlyFilter] = useState('')

  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [products, setProducts] = useState<Product[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [selectedPo, setSelectedPo] = useState<PurchaseOrder | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [editingPo, setEditingPo] = useState<PurchaseOrder | null>(null)
  const [simPrefill, setSimPrefill] = useState<{
    productId?: number
    supplierId?: number | null
    quantity?: string
  } | null>(
    contextProductId !== null
      ? { productId: contextProductId, quantity: '1' }
      : null
  )

  useEffect(() => {
    if (contextProductId !== null && !locationState?.prefill) {
      setActiveTab('simulator')
      setSimPrefill({ productId: contextProductId, quantity: '1' })
    }
  }, [contextProductId, locationState?.prefill])

  const canCreateOrEditPo =
    activeWorkspace === 'purchase_manager' || activeWorkspace === 'store_manager'

  const supplierNameMap = useMemo(() => {
    const map = new Map<number, string>()
    for (const s of suppliers) map.set(s.id, s.supplier_name)
    return map
  }, [suppliers])

  const productNameMap = useMemo(() => {
    const map = new Map<number, string>()
    for (const p of products) map.set(p.id, `${p.stock_code} — ${p.description}`)
    return map
  }, [products])

  const loadReferenceData = useCallback(async () => {
    try {
      const [supRes, prodRes] = await Promise.all([
        m02Api.listSuppliers({ page: 1, page_size: 100, is_active: true }, activeWorkspace),
        listProducts({ page: 1, page_size: 100, is_active: true }, activeWorkspace),
      ])
      setSuppliers(supRes.items)
      setProducts(prodRes.items)
    } catch {
      // Non-fatal: PO list still works with IDs if catalog/supplier lookups fail
    }
  }, [activeWorkspace])

  const fetchOrders = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listPurchaseOrders(
        {
          page,
          page_size: pageSize,
          order_status: (statusFilter || undefined) as POStatus | undefined,
          supplier_id: supplierFilter ? Number(supplierFilter) : undefined,
          split_review_flagged:
            splitOnlyFilter === 'true'
              ? true
              : splitOnlyFilter === 'false'
                ? false
                : undefined,
        },
        activeWorkspace
      )
      setOrders(res.items)
      setTotal(res.total)
      setTotalPages(res.total_pages)
    } catch (err) {
      setError(formatM11ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [page, pageSize, statusFilter, supplierFilter, splitOnlyFilter, activeWorkspace])

  useEffect(() => {
    void loadReferenceData()
  }, [loadReferenceData])

  useEffect(() => {
    void fetchOrders()
  }, [fetchOrders])

  async function handleOpenDetail(po: PurchaseOrder) {
    setSelectedPo(po)
    try {
      const fresh = await getPurchaseOrder(po.id, activeWorkspace)
      setSelectedPo(fresh)
    } catch {
      // Keep row snapshot if detail refresh fails
    }
  }

  function handleClearFilters() {
    setStatusFilter('')
    setSupplierFilter('')
    setSplitOnlyFilter('')
    setPage(1)
  }

  function handlePoSaved(saved: PurchaseOrder) {
    setSelectedPo(saved)
    void fetchOrders()
  }

  const columns: TableColumn<PurchaseOrder>[] = [
    {
      key: 'po_number',
      header: 'PO Number',
      render: (row) => (
        <div>
          <div className="font-mono font-semibold">{row.po_number}</div>
          <div className="text-xs text-slate-500">Order: {row.order_date}</div>
        </div>
      ),
    },
    {
      key: 'supplier_id',
      header: 'Supplier',
      render: (row) => supplierNameMap.get(row.supplier_id) ?? `Supplier #${row.supplier_id}`,
    },
    {
      key: 'expected_delivery_date',
      header: 'Expected Delivery',
      render: (row) => (
        <span className="font-mono text-xs">{row.expected_delivery_date ?? '—'}</span>
      ),
    },
    {
      key: 'total_cost',
      header: 'Total',
      render: (row) => (
        <span className="font-mono font-medium">
          {row.currency_code} {row.total_cost}
        </span>
      ),
    },
    {
      key: 'order_status',
      header: 'Status',
      render: (row) => {
        const badge = PO_STATUS_BADGE[row.order_status] ?? {
          label: row.order_status,
          variant: 'neutral' as const,
        }
        return <StatusBadge variant={badge.variant}>{badge.label}</StatusBadge>
      },
    },
    {
      key: 'governance',
      header: 'Governance',
      render: (row) => (
        <div className="flex flex-wrap gap-1 text-xs">
          {row.approval_tier && (
            <StatusBadge variant="info">
              {row.approval_tier === 'tier1_routine' ? 'Tier 1' : 'Tier 2 SM'}
            </StatusBadge>
          )}
          {row.escalation_required && <StatusBadge variant="warning">Escalated</StatusBadge>}
          {row.split_review_flagged && <StatusBadge variant="danger">Split Flag</StatusBadge>}
          {!row.approval_tier && !row.escalation_required && !row.split_review_flagged && (
            <span className="text-slate-400">—</span>
          )}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <Button type="button" size="sm" variant="secondary" onClick={() => void handleOpenDetail(row)}>
          View / Manage
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="M11 — Purchase Planning & Procurement"
        description="Stateless demand-driven procurement simulator, DDR-09 governed Purchase Orders, and atomic goods receiving."
        actions={
          canCreateOrEditPo ? (
            <Button
              type="button"
              onClick={() => {
                setEditingPo(null)
                setSimPrefill(null)
                setFormOpen(true)
              }}
            >
              + New Draft PO
            </Button>
          ) : undefined
        }
      />

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        <Button
          type="button"
          variant={activeTab === 'orders' ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setActiveTab('orders')}
        >
          Purchase Orders ({total})
        </Button>
        <Button
          type="button"
          variant={activeTab === 'simulator' ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setActiveTab('simulator')}
        >
          Procurement Simulator
        </Button>
        <Button
          type="button"
          variant={activeTab === 'settings' ? 'primary' : 'secondary'}
          size="sm"
          onClick={() => setActiveTab('settings')}
        >
          Governance Settings
        </Button>
      </div>

      {activeTab === 'orders' && (
        <Card>
          <CardHeader>
            <CardTitle>Purchase Orders</CardTitle>
            <CardDescription>
              Filter by lifecycle status, supplier, or DDR-09 split-review flag.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <Select
                label="Status"
                aria-label="Filter Status"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value)
                  setPage(1)
                }}
                options={[
                  { value: '', label: 'All Statuses' },
                  { value: 'draft', label: 'Draft' },
                  { value: 'submitted', label: 'Submitted' },
                  { value: 'approved', label: 'Approved' },
                  { value: 'partially_received', label: 'Partially Received' },
                  { value: 'received', label: 'Received' },
                  { value: 'rejected', label: 'Rejected' },
                  { value: 'cancelled', label: 'Cancelled' },
                ]}
              />
              <Select
                label="Supplier"
                aria-label="Filter Supplier"
                value={supplierFilter}
                onChange={(e) => {
                  setSupplierFilter(e.target.value)
                  setPage(1)
                }}
                options={[
                  { value: '', label: 'All Suppliers' },
                  ...suppliers.map((s) => ({
                    value: String(s.id),
                    label: `${s.supplier_name} (#${s.id})`,
                  })),
                ]}
              />
              <Select
                label="Split Review"
                aria-label="Filter Split Review"
                value={splitOnlyFilter}
                onChange={(e) => {
                  setSplitOnlyFilter(e.target.value)
                  setPage(1)
                }}
                options={[
                  { value: '', label: 'All' },
                  { value: 'true', label: 'Flagged Only' },
                  { value: 'false', label: 'Not Flagged' },
                ]}
              />
              <div className="flex items-end">
                <Button type="button" variant="secondary" onClick={handleClearFilters}>
                  Clear Filters
                </Button>
              </div>
            </div>

            {loading ? (
              <div className="flex justify-center py-10">
                <LoadingSpinner label="Loading purchase orders..." />
              </div>
            ) : error ? (
              <ErrorState message={error} onRetry={() => void fetchOrders()} />
            ) : orders.length === 0 ? (
              <EmptyState
                title="No purchase orders found"
                description="Adjust your filters or create a new draft Purchase Order."
              />
            ) : (
              <>
                <Table
                  columns={columns}
                  data={orders}
                  getRowKey={(row) => row.id}
                />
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
      )}

      {activeTab === 'simulator' && (
        <SimulatorPanel
          products={products}
          suppliers={suppliers}
          workspace={activeWorkspace}
          initialPrefill={locationState?.prefill ?? null}
          onDraftPoFromSimulation={(prefill) => {
            setEditingPo(null)
            setSimPrefill(prefill)
            setFormOpen(true)
          }}
        />
      )}

      {activeTab === 'settings' && <ProcurementSettingsPanel workspace={activeWorkspace} />}

      <PurchaseOrderFormModal
        isOpen={formOpen}
        onClose={() => setFormOpen(false)}
        onSaved={handlePoSaved}
        editingOrder={editingPo}
        prefill={simPrefill}
        suppliers={suppliers}
        products={products}
        workspace={activeWorkspace}
      />

      <PurchaseOrderDetailModal
        po={selectedPo}
        isOpen={selectedPo !== null}
        onClose={() => setSelectedPo(null)}
        onUpdated={(updated) => {
          setSelectedPo(updated)
          void fetchOrders()
        }}
        onEdit={(po) => {
          setSelectedPo(null)
          setEditingPo(po)
          setSimPrefill(null)
          setFormOpen(true)
        }}
        workspace={activeWorkspace}
        supplierNameMap={supplierNameMap}
        productNameMap={productNameMap}
      />
    </div>
  )
}
