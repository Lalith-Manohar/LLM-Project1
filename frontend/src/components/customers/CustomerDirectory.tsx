import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  CustomerApiError,
  getCustomer,
  listCustomers,
  updateCustomerStatus,
} from '../../services/customerApi'
import { CustomerListResponse, CustomerResponse } from '../../types/customer'
import { CustomerDetailDrawer } from './CustomerDetailDrawer'
import { CustomerFormModal } from './CustomerFormModal'
import './customers.css'

const PAGE_SIZE = 25

export const CustomerDirectory: React.FC = () => {
  // Draft filter inputs vs applied query filters
  const [searchInput, setSearchInput] = useState('')
  const [countryInput, setCountryInput] = useState('')
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all')

  const [appliedSearch, setAppliedSearch] = useState('')
  const [appliedCountry, setAppliedCountry] = useState('')
  const [appliedStatus, setAppliedStatus] = useState<'all' | 'active' | 'inactive'>('all')
  const [page, setPage] = useState(1)

  // Directory state
  const [data, setData] = useState<CustomerListResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  // Modal / Drawer state
  const [formOpen, setFormOpen] = useState(false)
  const [editingCustomer, setEditingCustomer] = useState<CustomerResponse | null>(null)
  const [selectedCustomer, setSelectedCustomer] = useState<CustomerResponse | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [statusBusyId, setStatusBusyId] = useState<number | null>(null)

  const selectedCustomerIdRef = useRef<number | null>(null)
  const fetchSeqRef = useRef(0)

  const fetchDirectory = useCallback(async () => {
    const reqSeq = ++fetchSeqRef.current
    setLoading(true)
    setErrorMsg(null)
    try {
      const isActive =
        appliedStatus === 'all' ? undefined : appliedStatus === 'active'
      const result = await listCustomers({
        search: appliedSearch || undefined,
        country: appliedCountry || undefined,
        is_active: isActive,
        page,
        page_size: PAGE_SIZE,
      })
      if (reqSeq !== fetchSeqRef.current) return
      setData(result)
    } catch (err) {
      if (reqSeq !== fetchSeqRef.current) return
      setData(null)
      if (err instanceof CustomerApiError) {
        setErrorMsg(`[HTTP ${err.status}] ${err.message}`)
      } else {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to load customers.')
      }
    } finally {
      if (reqSeq === fetchSeqRef.current) {
        setLoading(false)
      }
    }
  }, [appliedSearch, appliedCountry, appliedStatus, page])

  useEffect(() => {
    fetchDirectory()
  }, [fetchDirectory])

  const handleApplyFilters = (e: React.FormEvent) => {
    e.preventDefault()
    setPage(1)
    setAppliedSearch(searchInput.trim())
    setAppliedCountry(countryInput.trim())
    setAppliedStatus(statusFilter)
  }

  const handleResetFilters = () => {
    setSearchInput('')
    setCountryInput('')
    setStatusFilter('all')
    setPage(1)
    setAppliedSearch('')
    setAppliedCountry('')
    setAppliedStatus('all')
  }

  const handleOpenCreate = () => {
    setEditingCustomer(null)
    setFormOpen(true)
  }

  const handleOpenEdit = (customer: CustomerResponse) => {
    selectedCustomerIdRef.current = null
    setSelectedCustomer(null)
    setEditingCustomer(customer)
    setFormOpen(true)
  }

  const handleSelectCustomer = async (customer: CustomerResponse) => {
    selectedCustomerIdRef.current = customer.id
    setActionError(null)
    setSelectedCustomer(customer)
    try {
      const fresh = await getCustomer(customer.id)
      if (selectedCustomerIdRef.current !== customer.id) return
      setSelectedCustomer(fresh)
    } catch (err) {
      if (selectedCustomerIdRef.current !== customer.id) return
      if (err instanceof CustomerApiError) {
        setActionError(`[HTTP ${err.status}] ${err.message}`)
      }
    }
  }

  const handleToggleStatus = async (customer: CustomerResponse) => {
    const nextActive = !customer.is_active
    const verb = nextActive ? 'reactivate' : 'deactivate'
    if (!window.confirm(`Are you sure you want to ${verb} "${customer.customer_name}"?`)) {
      return
    }

    setStatusBusyId(customer.id)
    setActionError(null)
    try {
      const updated = await updateCustomerStatus(customer.id, { is_active: nextActive })
      if (selectedCustomer?.id === updated.id) {
        setSelectedCustomer(updated)
      }
      await fetchDirectory()
    } catch (err) {
      const msg =
        err instanceof CustomerApiError
          ? `[HTTP ${err.status}] ${err.message}`
          : err instanceof Error
            ? err.message
            : 'Status update failed.'
      if (selectedCustomer?.id === customer.id) {
        setActionError(msg)
      } else {
        setErrorMsg(msg)
      }
    } finally {
      setStatusBusyId(null)
    }
  }

  const handleSaved = async () => {
    setFormOpen(false)
    setEditingCustomer(null)
    await fetchDirectory()
  }

  const items = data?.items ?? []
  const totalPages = data?.total_pages ?? 0

  return (
    <section className="m03-container" aria-label="Customer Management">
      <div className="card">
        <div className="m03-header-row">
          <div>
            <h2>Customer Directory (M03)</h2>
            <p className="section-desc">
              Manage operational customer profiles, billing addresses, shipping destinations, and active status.
            </p>
          </div>
          <button type="button" className="m03-btn-primary" onClick={handleOpenCreate}>
            + New Customer
          </button>
        </div>

        <form className="m03-filter-bar" onSubmit={handleApplyFilters}>
          <input
            type="text"
            className="input-text m03-search-input"
            placeholder="Search name, email, phone, or UCI ref..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            aria-label="Search customers"
          />
          <input
            type="text"
            className="input-text m03-country-input"
            placeholder="Country (e.g. India)"
            value={countryInput}
            onChange={(e) => setCountryInput(e.target.value)}
            aria-label="Filter by country"
          />
          <select
            className="m03-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | 'active' | 'inactive')}
            aria-label="Filter by status"
          >
            <option value="all">All Statuses</option>
            <option value="active">Active Only</option>
            <option value="inactive">Inactive Only</option>
          </select>
          <button type="submit" className="m03-btn-primary">Search</button>
          <button type="button" className="m03-btn-secondary" onClick={handleResetFilters}>Reset</button>
        </form>

        {errorMsg && (
          <div className="m03-alert-error" role="alert">
            <span>{errorMsg}</span>
            <button type="button" className="m03-btn-secondary" onClick={fetchDirectory}>
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div className="m03-state-box">Loading customers...</div>
        ) : !errorMsg && items.length === 0 ? (
          <div className="m03-state-box">
            No customers found matching the current filters.
          </div>
        ) : (
          <div className="m03-table-wrap">
            <table className="m03-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Contact</th>
                  <th>Location</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((cust) => (
                  <tr key={cust.id}>
                    <td>
                      <button
                        type="button"
                        className="m03-link-btn"
                        onClick={() => handleSelectCustomer(cust)}
                      >
                        {cust.customer_name}
                      </button>
                      {cust.uci_customer_ref && (
                        <div className="m03-subtext">UCI: {cust.uci_customer_ref}</div>
                      )}
                    </td>
                    <td>
                      <div>{cust.email || '—'}</div>
                      <div className="m03-subtext">{cust.phone || '—'}</div>
                    </td>
                    <td>
                      {cust.city}
                      {cust.state ? `, ${cust.state}` : ''} ({cust.country})
                    </td>
                    <td>
                      <span className={`m03-status-badge ${cust.is_active ? 'active' : 'inactive'}`}>
                        {cust.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="m03-actions-cell">
                      <button
                        type="button"
                        className="m03-btn-sm"
                        onClick={() => handleSelectCustomer(cust)}
                      >
                        View
                      </button>
                      <button
                        type="button"
                        className="m03-btn-sm"
                        onClick={() => handleOpenEdit(cust)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="m03-btn-sm"
                        disabled={statusBusyId === cust.id}
                        onClick={() => handleToggleStatus(cust)}
                      >
                        {statusBusyId === cust.id
                          ? '...'
                          : cust.is_active
                            ? 'Deactivate'
                            : 'Reactivate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && (
          <div className="m03-pagination">
            <span className="m03-subtext">
              Total: {data.total} customers (Page {data.page} of {Math.max(1, totalPages)})
            </span>
            <div className="m03-pagination-btns">
              <button
                type="button"
                className="m03-btn-secondary"
                disabled={page <= 1 || loading}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="m03-btn-secondary"
                disabled={page >= totalPages || loading}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {formOpen && (
        <CustomerFormModal
          customer={editingCustomer}
          onClose={() => {
            setFormOpen(false)
            setEditingCustomer(null)
          }}
          onSaved={handleSaved}
        />
      )}

      {selectedCustomer && (
        <CustomerDetailDrawer
          customer={selectedCustomer}
          statusBusy={statusBusyId === selectedCustomer.id}
          errorMsg={actionError}
          onClose={() => {
            selectedCustomerIdRef.current = null
            setSelectedCustomer(null)
            setActionError(null)
          }}
          onEdit={handleOpenEdit}
          onToggleStatus={handleToggleStatus}
        />
      )}
    </section>
  )
}
