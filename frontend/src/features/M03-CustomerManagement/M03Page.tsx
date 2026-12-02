import { useEffect, useState } from 'react'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { formatM03ApiError, m03Api } from './services/m03Api'
import type { Customer } from './types'

export function M03Page() {
  const { activeWorkspace } = useWorkspace()
  const [customers, setCustomers] = useState<Customer[]>([])
  const [search, setSearch] = useState('')
  const [activeFilter, setActiveFilter] = useState<'all' | 'active' | 'inactive'>('all')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [editingId, setEditingId] = useState<number | null>(null)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [billingAddress, setBillingAddress] = useState('')
  const [city, setCity] = useState('')
  const [postalCode, setPostalCode] = useState('')

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await m03Api.listCustomers(
        {
          search: search || undefined,
          is_active: activeFilter === 'all' ? undefined : activeFilter === 'active',
        },
        activeWorkspace
      )
      setCustomers(res.items)
    } catch (err) {
      setError(formatM03ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [activeFilter])

  const resetForm = () => {
    setEditingId(null)
    setName('')
    setEmail('')
    setPhone('')
    setBillingAddress('')
    setCity('')
    setPostalCode('')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    const payload = {
      customer_name: name,
      email: email || undefined,
      phone: phone || undefined,
      billing_address: billingAddress,
      city,
      postal_code: postalCode,
      country: 'India',
    }
    try {
      if (editingId) {
        await m03Api.updateCustomer(editingId, payload, activeWorkspace)
      } else {
        await m03Api.createCustomer(payload, activeWorkspace)
      }
      resetForm()
      await load()
    } catch (err) {
      setError(formatM03ApiError(err))
    }
  }

  const handleToggleStatus = async (cust: Customer) => {
    setError(null)
    try {
      await m03Api.setCustomerStatus(cust.id, !cust.is_active, activeWorkspace)
      await load()
    } catch (err) {
      setError(formatM03ApiError(err))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">M03 — Customer Management</h2>
          <p className="text-sm text-slate-500">Manual customer directory, billing contacts, and soft activation control.</p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            placeholder="Search customer, city, email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rounded border px-3 py-1.5 text-sm"
          />
          <select
            value={activeFilter}
            onChange={(e) => setActiveFilter(e.target.value as 'all' | 'active' | 'inactive')}
            className="rounded border px-2 py-1.5 text-sm"
          >
            <option value="all">All</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
          <button type="button" onClick={() => void load()} className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white">
            Search
          </button>
        </div>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 rounded-lg border bg-white p-4 sm:grid-cols-6">
        <input required placeholder="Customer Name" value={name} onChange={(e) => setName(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input required placeholder="Billing Address" value={billingAddress} onChange={(e) => setBillingAddress(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input required placeholder="City" value={city} onChange={(e) => setCity(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <div className="flex gap-2">
          <input required placeholder="Postal Code" value={postalCode} onChange={(e) => setPostalCode(e.target.value)} className="w-24 rounded border px-2 py-1.5 text-sm" />
          <button type="submit" className="flex-1 rounded bg-slate-900 px-3 py-1.5 text-sm font-medium text-white">
            {editingId ? 'Save' : 'Add'}
          </button>
          {editingId && (
            <button type="button" onClick={resetForm} className="rounded border px-2 py-1.5 text-sm">
              Cancel
            </button>
          )}
        </div>
      </form>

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
                <th className="py-2">City</th>
                <th className="py-2">Contact</th>
                <th className="py-2">Status</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {customers.map((c) => (
                <tr key={c.id}>
                  <td className="py-2 font-mono text-xs">{c.id}</td>
                  <td className="py-2 font-medium">{c.customer_name}</td>
                  <td className="py-2">{c.city}</td>
                  <td className="py-2">{c.email || c.phone || '—'}</td>
                  <td className="py-2">{c.is_active ? 'Active' : 'Inactive'}</td>
                  <td className="py-2 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(c.id)
                        setName(c.customer_name)
                        setEmail(c.email ?? '')
                        setPhone(c.phone ?? '')
                        setBillingAddress(c.billing_address)
                        setCity(c.city)
                        setPostalCode(c.postal_code)
                      }}
                      className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleToggleStatus(c)}
                      className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      {c.is_active ? 'Deactivate' : 'Reactivate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
