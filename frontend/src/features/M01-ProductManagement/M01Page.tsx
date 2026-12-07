import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Plus } from 'lucide-react'
import {
  Button,
  Card,
  CardContent,
  ConfirmDialog,
  ErrorState,
  Input,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { parseEntityContext } from '@/utils/contextualNavigation'
import { CategorySection } from './components/CategorySection'
import { ProductFormModal } from './components/ProductFormModal'
import { UomConversionsModal } from './components/UomConversionsModal'
import {
  formatM01ApiError,
  listCategories,
  listProducts,
  updateProductStatus,
} from './services/m01Api'
import type { Category, Product, ProductSortField, SortDirection } from './types'

// M01 Product Management: lists catalog SKUs and categories, keeps unpriced historical
// UCI SKUs clearly labeled alongside priced INR products, and manages product/UoM modals.
export function M01Page() {
  const { activeWorkspace } = useWorkspace()
  const [searchParams] = useSearchParams()
  const entityCtx = parseEntityContext(searchParams)
  const initialContextSku =
    entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku ? entityCtx.sku : ''
  const canManage = activeWorkspace === 'store_manager'

  const [activeTab, setActiveTab] = useState<'products' | 'categories'>('products')

  // Products filters & pagination
  const [products, setProducts] = useState<Product[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [search, setSearch] = useState(initialContextSku)
  const hadContextRef = useRef(Boolean(initialContextSku))

  useEffect(() => {
    if (entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku) {
      hadContextRef.current = true
      setActiveTab('products')
      setSearch(entityCtx.sku)
      setPage(1)
    } else if (hadContextRef.current) {
      hadContextRef.current = false
      setSearch('')
      setPage(1)
    }
  }, [entityCtx?.valid, entityCtx?.entityType, entityCtx?.entityId, entityCtx?.sku])
  const [categoryId, setCategoryId] = useState('')
  const [activeFilter, setActiveFilter] = useState('')
  const [uciFilter, setUciFilter] = useState('')
  const [minPrice, setMinPrice] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [sortBy, setSortBy] = useState<ProductSortField>('stock_code')
  const [sortDir, setSortDir] = useState<SortDirection>('asc')

  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [uomProduct, setUomProduct] = useState<Product | null>(null)
  const [statusTarget, setStatusTarget] = useState<Product | null>(null)
  const [statusSaving, setStatusSaving] = useState(false)

  const loadCategoryOptions = useCallback(async () => {
    try {
      const res = await listCategories({ page: 1, page_size: 100 }, activeWorkspace)
      setCategories(res.items)
    } catch {
      // Category dropdown fallback stays empty if categories endpoint fails.
    }
  }, [activeWorkspace])

  const loadProducts = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listProducts(
        {
          page,
          page_size: 20,
          search: search || undefined,
          category_id: categoryId ? Number(categoryId) : undefined,
          is_active:
            activeFilter === 'active'
              ? true
              : activeFilter === 'inactive'
                ? false
                : undefined,
          is_uci_baseline:
            uciFilter === 'uci'
              ? true
              : uciFilter === 'operational'
                ? false
                : undefined,
          min_price: minPrice || undefined,
          max_price: maxPrice || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
        },
        activeWorkspace
      )
      setProducts(res.items)
      setTotal(res.total)
      setTotalPages(res.total_pages)
    } catch (err) {
      setError(formatM01ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [
    page,
    search,
    categoryId,
    activeFilter,
    uciFilter,
    minPrice,
    maxPrice,
    sortBy,
    sortDir,
    activeWorkspace,
  ])

  useEffect(() => {
    void loadCategoryOptions()
  }, [loadCategoryOptions])

  useEffect(() => {
    if (activeTab === 'products') {
      void loadProducts()
    }
  }, [activeTab, loadProducts])

  const handleToggleProductStatus = async () => {
    if (!statusTarget) return
    setStatusSaving(true)
    setActionError(null)
    try {
      await updateProductStatus(
        statusTarget.id,
        {
          is_active: !statusTarget.is_active,
          selected_workspace: activeWorkspace,
          action_source: 'UI',
        },
        activeWorkspace
      )
      setStatusTarget(null)
      await loadProducts()
    } catch (err) {
      setActionError(formatM01ApiError(err).message)
      setStatusTarget(null)
    } finally {
      setStatusSaving(false)
    }
  }

  const categoryNameById = new Map(categories.map((c) => [c.id, c.name]))

  const columns: TableColumn<Product>[] = [
    {
      key: 'stock_code',
      header: 'Stock Code',
      render: (p) => <span className="font-mono font-medium">{p.stock_code}</span>,
    },
    { key: 'description', header: 'Description', render: (p) => p.description },
    {
      key: 'category',
      header: 'Category',
      render: (p) => (p.category_id ? categoryNameById.get(p.category_id) ?? `#${p.category_id}` : '—'),
    },
    {
      key: 'price',
      header: 'Unit Price',
      render: (p) =>
        Number(p.current_unit_price) <= 0 ? (
          <StatusBadge variant="neutral">
            {p.is_uci_baseline ? 'Unpriced (Historical)' : 'Unpriced'}
          </StatusBadge>
        ) : (
          `${p.currency_code} ${p.current_unit_price}`
        ),
    },
    { key: 'uom', header: 'Base UoM', render: (p) => p.base_uom },
    {
      key: 'origin',
      header: 'Origin',
      render: (p) => (
        <StatusBadge variant={p.is_uci_baseline ? 'info' : 'neutral'}>
          {p.is_uci_baseline ? 'UCI Baseline' : 'Operational'}
        </StatusBadge>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (p) => (
        <StatusBadge variant={p.is_active ? 'success' : 'neutral'}>
          {p.is_active ? 'Active' : 'Inactive'}
        </StatusBadge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (p) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Button variant="outline" size="sm" onClick={() => setUomProduct(p)}>
            View / UoM
          </Button>
          <RelatedModulesMenu entityType="product" entityId={p.id} sku={p.stock_code} />
          {canManage && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setEditingProduct(p)
                  setFormOpen(true)
                }}
              >
                Edit
              </Button>
              <Button variant="outline" size="sm" onClick={() => setStatusTarget(p)}>
                {p.is_active ? 'Deactivate' : 'Activate'}
              </Button>
            </>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="M01 — Product Management"
        description="Master SKU catalog, categories, INR pricing, and UoM conversions."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Product Management' }]}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge variant={canManage ? 'info' : 'neutral'}>
              {canManage ? 'Store Manager (Full Access)' : 'Read-Only View'}
            </StatusBadge>
            {canManage && activeTab === 'products' && (
              <Button
                size="sm"
                onClick={() => {
                  setEditingProduct(null)
                  setFormOpen(true)
                }}
              >
                <Plus className="h-4 w-4" />
                Create Product
              </Button>
            )}
          </div>
        }
      />

      <div role="tablist" className="flex gap-2 border-b border-slate-200 dark:border-slate-800">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'products'}
          onClick={() => setActiveTab('products')}
          className={`border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
            activeTab === 'products'
              ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
              : 'border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
          }`}
        >
          Products
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'categories'}
          onClick={() => setActiveTab('categories')}
          className={`border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
            activeTab === 'categories'
              ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
              : 'border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
          }`}
        >
          Categories
        </button>
      </div>

      {activeTab === 'products' ? (
        <div className="space-y-4">
          <Card>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Input
                label="Search"
                placeholder="Stock code or description..."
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
                placeholder="All Categories"
                options={categories.map((c) => ({ value: String(c.id), label: c.name }))}
              />
              <Select
                label="Status"
                value={activeFilter}
                onChange={(e) => {
                  setActiveFilter(e.target.value)
                  setPage(1)
                }}
                placeholder="All Statuses"
                options={[
                  { value: 'active', label: 'Active' },
                  { value: 'inactive', label: 'Inactive' },
                ]}
              />
              <Select
                label="Origin"
                value={uciFilter}
                onChange={(e) => {
                  setUciFilter(e.target.value)
                  setPage(1)
                }}
                placeholder="All Origins"
                options={[
                  { value: 'uci', label: 'UCI Baseline' },
                  { value: 'operational', label: 'Operational' },
                ]}
              />
              <Input
                label="Min Price (INR)"
                type="number"
                min="0"
                step="0.01"
                value={minPrice}
                onChange={(e) => {
                  setMinPrice(e.target.value)
                  setPage(1)
                }}
              />
              <Input
                label="Max Price (INR)"
                type="number"
                min="0"
                step="0.01"
                value={maxPrice}
                onChange={(e) => {
                  setMaxPrice(e.target.value)
                  setPage(1)
                }}
              />
              <Select
                label="Sort By"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as ProductSortField)
                  setPage(1)
                }}
                options={[
                  { value: 'stock_code', label: 'Stock Code' },
                  { value: 'description', label: 'Description' },
                  { value: 'current_unit_price', label: 'Unit Price' },
                  { value: 'created_at', label: 'Created Date' },
                ]}
              />
              <Select
                label="Sort Direction"
                value={sortDir}
                onChange={(e) => {
                  setSortDir(e.target.value as SortDirection)
                  setPage(1)
                }}
                options={[
                  { value: 'asc', label: 'Ascending' },
                  { value: 'desc', label: 'Descending' },
                ]}
              />
            </CardContent>
          </Card>

          {actionError && <ErrorState message={actionError} />}

          {error ? (
            <ErrorState message={error} onRetry={loadProducts} />
          ) : (
            <Table
              columns={columns}
              data={products}
              getRowKey={(p) => p.id}
              loading={loading}
              emptyTitle="No products found"
              emptyDescription="No catalog products match your current search or filter criteria."
            />
          )}

          <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>
              Total: {total} products (Page {page} of {Math.max(1, totalPages)})
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1 || loading}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages || loading}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <CategorySection
          workspace={activeWorkspace}
          canManage={canManage}
          onCategoriesChanged={loadCategoryOptions}
        />
      )}

      <ProductFormModal
        open={formOpen}
        product={editingProduct}
        categories={categories}
        workspace={activeWorkspace}
        onClose={() => setFormOpen(false)}
        onSaved={() => {
          void loadProducts()
        }}
      />

      <UomConversionsModal
        product={uomProduct}
        workspace={activeWorkspace}
        canManage={canManage}
        onClose={() => setUomProduct(null)}
      />

      <ConfirmDialog
        open={statusTarget !== null}
        onClose={() => setStatusTarget(null)}
        onConfirm={handleToggleProductStatus}
        title={statusTarget?.is_active ? 'Deactivate Product?' : 'Activate Product?'}
        message={`Confirm ${statusTarget?.is_active ? 'deactivating' : 'activating'} SKU "${statusTarget?.stock_code}".`}
        confirmLabel={statusTarget?.is_active ? 'Deactivate' : 'Activate'}
        danger={Boolean(statusTarget?.is_active)}
        loading={statusSaving}
      />
    </div>
  )
}
