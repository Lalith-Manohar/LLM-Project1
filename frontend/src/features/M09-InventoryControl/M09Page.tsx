import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingSpinner,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import { parseEntityContext } from '@/utils/contextualNavigation'
import { InventoryDetailPanel } from './components/InventoryDetailPanel'
import {
  formatM09ApiError,
  getInventoryItem,
  listInventory,
  listInventoryCategories,
} from './services/m09Api'
import type {
  CategoryOption,
  InventorySortBy,
  InventoryStockItem,
  InventorySummary,
  SortDir,
  StockStatus,
} from './types'

const STATUS_BADGE_MAP: Record<StockStatus, { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' }> = {
  in_stock: { label: 'In Stock', variant: 'success' },
  low_stock: { label: 'Low Stock', variant: 'warning' },
  out_of_stock: { label: 'Out of Stock', variant: 'danger' },
  inactive: { label: 'Inactive', variant: 'neutral' },
}

// M09 Inventory Control: displays the 5 separate stock metrics (Physical, Reserved,
// Available, Incoming, Projected Available) and product detail panels via /api/v1/inventory.
export function M09Page() {
  const { activeWorkspace } = useWorkspace()
  const [searchParams] = useSearchParams()
  const entityCtx = parseEntityContext(searchParams)
  const contextSku =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku ? entityCtx.sku : ''
  const contextProductId =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.entityId
      ? Number(entityCtx.entityId)
      : null

  const [items, setItems] = useState<InventoryStockItem[]>([])
  const [summary, setSummary] = useState<InventorySummary | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize] = useState(25)
  const [totalPages, setTotalPages] = useState(0)

  const [search, setSearch] = useState(contextSku)
  const hadContextRef = useRef(Boolean(contextSku))

  useEffect(() => {
    if (contextSku) {
      hadContextRef.current = true
      setSearch(contextSku)
      setPage(1)
    } else if (hadContextRef.current) {
      hadContextRef.current = false
      setSearch('')
      setSelectedItem(null)
      setPage(1)
    }
  }, [contextSku, contextProductId])
  const [categoryId, setCategoryId] = useState<string>('')
  const [activeFilter, setActiveFilter] = useState<string>('')
  const [stockStatus, setStockStatus] = useState<string>('')
  const [lowStockOnly, setLowStockOnly] = useState(false)
  const [sortBy, setSortBy] = useState<InventorySortBy>('stock_code')
  const [sortDir, setSortDir] = useState<SortDir>('asc')

  const [categories, setCategories] = useState<CategoryOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedItem, setSelectedItem] = useState<InventoryStockItem | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const fetchInventory = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listInventory(
        {
          page,
          page_size: pageSize,
          search: search.trim() || undefined,
          category_id: categoryId ? Number(categoryId) : undefined,
          is_active: activeFilter === '' ? undefined : activeFilter === 'true',
          stock_status: (stockStatus || undefined) as StockStatus | undefined,
          low_stock_only: lowStockOnly || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
        },
        activeWorkspace
      )
      setItems(res.items)
      setSummary(res.summary)
      setTotal(res.total)
      setTotalPages(res.total_pages)
      if (contextSku) {
        const match = res.items.find(
          (i) =>
            (contextProductId !== null && i.product_id === contextProductId) ||
            i.stock_code.toUpperCase() === contextSku.toUpperCase()
        )
        if (match) {
          setSelectedItem(match)
        }
      }
    } catch (err) {
      setError(formatM09ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [
    page,
    pageSize,
    search,
    categoryId,
    activeFilter,
    stockStatus,
    lowStockOnly,
    sortBy,
    sortDir,
    activeWorkspace,
    contextSku,
    contextProductId,
  ])

  useEffect(() => {
    void fetchInventory()
  }, [fetchInventory])

  useEffect(() => {
    let active = true
    listInventoryCategories(activeWorkspace)
      .then((cats) => {
        if (active) setCategories(cats)
      })
      .catch(() => {
        if (active) setCategories([])
      })
    return () => {
      active = false
    }
  }, [activeWorkspace])

  async function handleOpenDetail(productId: number) {
    setDetailLoading(true)
    setError(null)
    try {
      const detail = await getInventoryItem(productId, activeWorkspace)
      setSelectedItem(detail)
    } catch (err) {
      setError(formatM09ApiError(err).message)
    } finally {
      setDetailLoading(false)
    }
  }

  function handleDetailUpdated(updated: InventoryStockItem) {
    setSelectedItem(updated)
    void fetchInventory()
  }

  const columns: TableColumn<InventoryStockItem>[] = [
    {
      key: 'stock_code',
      header: 'SKU',
      render: (row) => <span className="font-mono font-medium">{row.stock_code}</span>,
    },
    {
      key: 'description',
      header: 'Product',
      render: (row) => (
        <div>
          <div className="font-medium text-slate-900 dark:text-slate-100">{row.description}</div>
          <div className="text-xs text-slate-500">{row.category_name ?? 'Uncategorized'}</div>
        </div>
      ),
    },
    { key: 'physical_stock', header: 'Physical', render: (row) => row.physical_stock },
    { key: 'reserved_stock', header: 'Reserved', render: (row) => row.reserved_stock },
    { key: 'available_stock', header: 'Available', render: (row) => row.available_stock },
    { key: 'incoming_stock', header: 'Incoming', render: (row) => row.incoming_stock },
    { key: 'projected_available_stock', header: 'Projected', render: (row) => row.projected_available_stock },
    { key: 'minimum_stock', header: 'Min Stock', render: (row) => row.minimum_stock },
    {
      key: 'stock_status',
      header: 'Status',
      render: (row) => {
        const badge = STATUS_BADGE_MAP[row.stock_status]
        return <StatusBadge variant={badge.variant}>{badge.label}</StatusBadge>
      },
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleOpenDetail(row.product_id)}
            disabled={detailLoading}
          >
            Details
          </Button>
          <RelatedModulesMenu entityType="product" entityId={row.product_id} sku={row.stock_code} />
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory Control"
        description="Authoritative five-metric stock visibility, audited adjustments, and per-SKU thresholds."
      />

      {selectedItem ? (
        <InventoryDetailPanel
          item={selectedItem}
          workspace={activeWorkspace}
          onBack={() => setSelectedItem(null)}
          onUpdated={handleDetailUpdated}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Total Inventory Items</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.total_inventory_items ?? 0}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Physical Stock</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.physical_stock ?? '0.0000'}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Reserved Stock</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.reserved_stock ?? '0.0000'}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Available Stock</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.available_stock ?? '0.0000'}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Incoming Stock</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.incoming_stock ?? '0.0000'}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-medium text-slate-500">Projected Available</CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {summary?.projected_available_stock ?? '0.0000'}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardContent className="pt-6">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
                <Input
                  label="Search SKU or Product"
                  type="search"
                  placeholder="Search stock code or description..."
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value)
                    setPage(1)
                  }}
                />
                <Select
                  label="Category"
                  value={categoryId}
                  onChange={(e) => {
                    setCategoryId(e.target.value)
                    setPage(1)
                  }}
                  options={[
                    { value: '', label: 'All Categories' },
                    ...categories.map((c) => ({ value: String(c.id), label: c.name })),
                  ]}
                />
                <Select
                  label="Product Active"
                  value={activeFilter}
                  onChange={(e) => {
                    setActiveFilter(e.target.value)
                    setPage(1)
                  }}
                  options={[
                    { value: '', label: 'All' },
                    { value: 'true', label: 'Active Only' },
                    { value: 'false', label: 'Inactive Only' },
                  ]}
                />
                <Select
                  label="Stock Status"
                  value={stockStatus}
                  onChange={(e) => {
                    setStockStatus(e.target.value)
                    setPage(1)
                  }}
                  options={[
                    { value: '', label: 'All Statuses' },
                    { value: 'in_stock', label: 'In Stock' },
                    { value: 'low_stock', label: 'Low Stock' },
                    { value: 'out_of_stock', label: 'Out of Stock' },
                    { value: 'inactive', label: 'Inactive' },
                  ]}
                />
                <Select
                  label="Sort By"
                  value={sortBy}
                  onChange={(e) => {
                    setSortBy(e.target.value as InventorySortBy)
                    setPage(1)
                  }}
                  options={[
                    { value: 'stock_code', label: 'SKU' },
                    { value: 'description', label: 'Description' },
                    { value: 'physical_stock', label: 'Physical Stock' },
                    { value: 'reserved_stock', label: 'Reserved Stock' },
                    { value: 'available_stock', label: 'Available Stock' },
                    { value: 'incoming_stock', label: 'Incoming Stock' },
                    { value: 'projected_available_stock', label: 'Projected Available' },
                    { value: 'minimum_stock', label: 'Minimum Stock' },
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
                    { value: 'asc', label: 'Ascending' },
                    { value: 'desc', label: 'Descending' },
                  ]}
                />
              </div>

              <div className="mt-4 flex items-center gap-2">
                <input
                  id="low-stock-only"
                  type="checkbox"
                  checked={lowStockOnly}
                  onChange={(e) => {
                    setLowStockOnly(e.target.checked)
                    setPage(1)
                  }}
                  className="h-4 w-4 rounded border-slate-300"
                />
                <label htmlFor="low-stock-only" className="text-sm text-slate-700 dark:text-slate-300">
                  Low-stock items only
                </label>
              </div>
            </CardContent>
          </Card>

          {loading ? (
            <div className="flex justify-center py-12">
              <LoadingSpinner label="Loading inventory..." />
            </div>
          ) : error ? (
            <ErrorState message={error} onRetry={() => void fetchInventory()} />
          ) : items.length === 0 ? (
            <EmptyState
              title="No inventory records found"
              description="Adjust your search or filters to view matching stock items."
            />
          ) : (
            <Card>
              <CardContent className="pt-6">
                <Table columns={columns} data={items} getRowKey={(row) => String(row.product_id)} />
                <div className="mt-4 flex items-center justify-between text-sm text-slate-600 dark:text-slate-300">
                  <span>
                    Page {page} of {Math.max(1, totalPages)} ({total} items)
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
        </>
      )}
    </div>
  )
}
