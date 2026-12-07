import { useCallback, useEffect, useRef, useState } from 'react'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { CustomerDetailDrawer } from './components/CustomerDetailDrawer'
import { CustomerFormModal } from './components/CustomerFormModal'
import { formatM03ApiError, m03Api } from './services/m03Api'
import type { Customer, CustomerCreatePayload, CustomerUpdatePayload } from './types'

// M03 Customer Management: handles manual customer creation/editing, active status,
// and detail inspection (CustomerDetailDrawer) without scraping UCI addresses.
export function M03Page() {
  const { activeWorkspace } = useWorkspace()
  const [customers, setCustomers] = useState<Customer[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(0)
  const pageSize = 25

  const [search, setSearch] = useState('')
  const [countryFilter, setCountryFilter] = useState('')
  const [activeFilter, setActiveFilter] = useState<'all' | 'active' | 'inactive'>('all')
  const [sortBy, setSortBy] = useState<'customer_name' | 'city' | 'country' | 'created_at'>('customer_name')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null)
  const [saving, setSaving] = useState(false)
  const [modalError, setModalError] = useState<string | null>(null)

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const fetchSeqRef = useRef(0)
  const selectedCustomerIdRef = useRef<number | null>(null)

  const load = useCallback(
    async (targetPage = page) => {
      const seq = ++fetchSeqRef.current
      setLoading(true)
      setError(null)
      try {
        const res = await m03Api.listCustomers(
          {
            search: search.trim() || undefined,
            country: countryFilter.trim() || undefined,
            is_active: activeFilter === 'all' ? undefined : activeFilter === 'active',
            sort_by: sortBy,
            sort_dir: sortDir,
            page: targetPage,
            page_size: pageSize,
          },
          activeWorkspace
        )
        if (seq !== fetchSeqRef.current) return
        setCustomers(res.items)
        setTotal(res.total)
        setPage(res.page)
        const computedPages =
          res.total_pages ?? (res.total > 0 ? Math.ceil(res.total / res.page_size) : 0)
        setTotalPages(computedPages)
      } catch (err) {
        if (seq !== fetchSeqRef.current) return
        setError(formatM03ApiError(err))
      } finally {
        if (seq === fetchSeqRef.current) {
          setLoading(false)
        }
      }
    },
    [activeWorkspace, activeFilter, countryFilter, page, search, sortBy, sortDir]
  )

  useEffect(() => {
    void load(page)
  }, [activeFilter, sortBy, sortDir, page])

  const openCreateModal = () => {
    setEditingCustomer(null)
    setModalError(null)
    setModalOpen(true)
  }

  const openEditModal = (cust: Customer) => {
    setEditingCustomer(cust)
    setModalError(null)
    setModalOpen(true)
  }

  const handleSaveCustomer = async (payload: CustomerCreatePayload | CustomerUpdatePayload) => {
    setSaving(true)
    setModalError(null)
    try {
      if (editingCustomer) {
        const updated = await m03Api.updateCustomer(editingCustomer.id, payload, activeWorkspace)
        if (selectedCustomerIdRef.current === updated.id) {
          setSelectedCustomer((prev) =>
            updated.spending_summary !== undefined
              ? updated
              : { ...updated, spending_summary: prev?.spending_summary }
          )
        }
      } else {
        await m03Api.createCustomer(payload as CustomerCreatePayload, activeWorkspace)
      }
      setModalOpen(false)
      await load(editingCustomer ? page : 1)
    } catch (err) {
      setModalError(formatM03ApiError(err))
    } finally {
      setSaving(false)
    }
  }

  const handleViewCustomer = async (cust: Customer) => {
    selectedCustomerIdRef.current = cust.id
    setSelectedCustomer(cust)
    setDetailLoading(true)
    try {
      const full = await m03Api.getCustomer(cust.id, activeWorkspace)
      if (selectedCustomerIdRef.current === cust.id) {
        setSelectedCustomer(full)
      }
    } catch (err) {
      if (selectedCustomerIdRef.current === cust.id) {
        setError(formatM03ApiError(err))
      }
    } finally {
      if (selectedCustomerIdRef.current === cust.id) {
        setDetailLoading(false)
      }
    }
  }

  const handleCloseDrawer = () => {
    selectedCustomerIdRef.current = null
    setSelectedCustomer(null)
    setDetailLoading(false)
  }

  const handleToggleStatus = async (cust: Customer) => {
    const actionLabel = cust.is_active ? 'deactivate' : 'reactivate'
    if (typeof window !== 'undefined' && !window.confirm(`Confirm ${actionLabel} "${cust.customer_name}"?`)) {
      return
    }
    setError(null)
    try {
      const updated = await m03Api.setCustomerStatus(cust.id, !cust.is_active, activeWorkspace)
      if (selectedCustomerIdRef.current === updated.id) {
        setSelectedCustomer((prev) =>
          updated.spending_summary !== undefined
            ? updated
            : { ...updated, spending_summary: prev?.spending_summary }
        )
      }
      await load(page)
    } catch (err) {
      setError(formatM03ApiError(err))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">M03 — Customer Management</h2>
          <p className="text-sm text-slate-500">
            Manual customer directory, billing/shipping contacts, and soft activation control.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          className="rounded bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          + Add Customer
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-white p-3">
        <input
          type="text"
          placeholder="Search name, city, email, phone, UCI ref..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="min-w-[220px] flex-1 rounded border px-3 py-1.5 text-sm"
        />
        <input
          type="text"
          placeholder="Country (e.g. India)"
          value={countryFilter}
          onChange={(e) => setCountryFilter(e.target.value)}
          className="w-40 rounded border px-3 py-1.5 text-sm"
        />
        <select
          value={activeFilter}
          onChange={(e) => {
            setPage(1)
            setActiveFilter(e.target.value as 'all' | 'active' | 'inactive')
          }}
          className="rounded border px-2.5 py-1.5 text-sm"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
        <select
          value={sortBy}
          onChange={(e) => {
            setPage(1)
            setSortBy(e.target.value as 'customer_name' | 'city' | 'country' | 'created_at')
          }}
          className="rounded border px-2.5 py-1.5 text-sm"
        >
          <option value="customer_name">Sort: Name</option>
          <option value="city">Sort: City</option>
          <option value="country">Sort: Country</option>
          <option value="created_at">Sort: Created</option>
        </select>
        <select
          value={sortDir}
          onChange={(e) => {
            setPage(1)
            setSortDir(e.target.value as 'asc' | 'desc')
          }}
          className="rounded border px-2.5 py-1.5 text-sm"
        >
          <option value="asc">Asc</option>
          <option value="desc">Desc</option>
        </select>
        <button
          type="button"
          onClick={() => {
            setPage(1)
            void load(1)
          }}
          className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white"
        >
          Search
        </button>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        {loading ? (
          <p className="text-sm text-slate-500">Loading customers...</p>
        ) : customers.length === 0 ? (
          <p className="text-sm text-slate-500">No customers found.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2">ID</th>
                <th className="py-2">Customer</th>
                <th className="py-2">Location</th>
                <th className="py-2">Contact</th>
                <th className="py-2">Status</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {customers.map((c) => {
                const isWalkInGuest = c.uci_customer_ref === 'NEXORA_WALK_IN_GUEST'
                return (
                  <tr key={c.id}>
                    <td className="py-2 font-mono text-xs">{c.id}</td>
                    <td className="py-2 font-medium">
                      {c.customer_name}
                      {isWalkInGuest && (
                        <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                          Walk-In Guest
                        </span>
                      )}
                    </td>
                    <td className="py-2">
                      {c.city}, {c.country}
                    </td>
                    <td className="py-2">{c.email || c.phone || '—'}</td>
                    <td className="py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs ${
                          c.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        {c.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-2 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => void handleViewCustomer(c)}
                        className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                      >
                        View
                      </button>
                      <button
                        type="button"
                        onClick={() => openEditModal(c)}
                        className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        disabled={isWalkInGuest && c.is_active}
                        onClick={() => void handleToggleStatus(c)}
                        className="rounded border px-2 py-1 text-xs hover:bg-slate-100 disabled:opacity-40"
                      >
                        {c.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}

        <div className="mt-4 flex items-center justify-between border-t pt-3 text-xs text-slate-600">
          <span>
            Showing {customers.length} of {total} customers (Page {page}
            {totalPages > 0 ? ` of ${totalPages}` : ''})
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1 || loading}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded border px-2.5 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={totalPages === 0 || page >= totalPages || loading}
              onClick={() => setPage((p) => p + 1)}
              className="rounded border px-2.5 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      <CustomerFormModal
        open={modalOpen}
        customer={editingCustomer}
        saving={saving}
        error={modalError}
        onClose={() => setModalOpen(false)}
        onSubmit={handleSaveCustomer}
      />

      <CustomerDetailDrawer
        customer={selectedCustomer}
        loading={detailLoading}
        onClose={handleCloseDrawer}
        onEdit={(cust) => {
          handleCloseDrawer()
          openEditModal(cust)
        }}
      />
    </div>
  )
}
