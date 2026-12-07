import { useEffect, useState } from 'react'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { SupplierProductsPanel } from './components/SupplierProductsPanel'
import { formatM02ApiError, m02Api } from './services/m02Api'
import type { Supplier } from './types'

// M02 Supplier Management: displays vendor records, active status filters, and
// supplier-product mappings (including lead times used by M11 and M14).
export function M02Page() {
  const { activeWorkspace } = useWorkspace()
  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [selected, setSelected] = useState<Supplier | null>(null)
  const [search, setSearch] = useState('')
  const [activeFilter, setActiveFilter] = useState<'all' | 'active' | 'inactive'>('all')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [editingId, setEditingId] = useState<number | null>(null)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [leadTime, setLeadTime] = useState('')

  const loadSuppliers = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await m02Api.listSuppliers(
        {
          search: search || undefined,
          is_active: activeFilter === 'all' ? undefined : activeFilter === 'active',
        },
        activeWorkspace
      )
      setSuppliers(res.items)
      if (selected) {
        setSelected(res.items.find((s) => s.id === selected.id) ?? null)
      }
    } catch (err) {
      setError(formatM02ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadSuppliers()
  }, [activeFilter, activeWorkspace])

  const resetForm = () => {
    setEditingId(null)
    setName('')
    setContact('')
    setEmail('')
    setPhone('')
    setLeadTime('')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      if (editingId) {
        await m02Api.updateSupplier(
          editingId,
          {
            supplier_name: name,
            contact_person: contact.trim() || null,
            email: email.trim() || null,
            phone: phone.trim() || null,
            lead_time_days: leadTime ? Number(leadTime) : null,
          },
          activeWorkspace
        )
      } else {
        await m02Api.createSupplier(
          {
            supplier_name: name,
            contact_person: contact.trim() || undefined,
            email: email.trim() || undefined,
            phone: phone.trim() || undefined,
            lead_time_days: leadTime ? Number(leadTime) : undefined,
          },
          activeWorkspace
        )
      }
      resetForm()
      await loadSuppliers()
    } catch (err) {
      setError(formatM02ApiError(err))
    }
  }

  const handleToggleStatus = async (sup: Supplier) => {
    setError(null)
    try {
      await m02Api.setSupplierStatus(sup.id, !sup.is_active, activeWorkspace)
      await loadSuppliers()
    } catch (err) {
      setError(formatM02ApiError(err))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">M02 — Supplier Management</h2>
          <p className="text-sm text-slate-500">Vendor directory, DDR-01 lead times, and DDR-07 supplier-product terms.</p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            placeholder="Search supplier or contact..."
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
          <button
            type="button"
            onClick={() => void loadSuppliers()}
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-800"
          >
            Search
          </button>
        </div>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 rounded-lg border bg-white p-4 sm:grid-cols-6">
        <input required placeholder="Supplier Name" value={name} onChange={(e) => setName(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input placeholder="Contact Person" value={contact} onChange={(e) => setContact(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input placeholder="Phone" value={phone} onChange={(e) => setPhone(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={1} max={365} placeholder="Lead Time (d)" value={leadTime} onChange={(e) => setLeadTime(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <div className="flex gap-2">
          <button type="submit" className="flex-1 rounded bg-slate-900 px-3 py-1.5 text-sm font-medium text-white">
            {editingId ? 'Save' : 'Add Supplier'}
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
          <p className="text-sm text-slate-500">Loading suppliers...</p>
        ) : suppliers.length === 0 ? (
          <p className="text-sm text-slate-500">No suppliers found.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2">Supplier</th>
                <th className="py-2">Contact</th>
                <th className="py-2">Default Lead Time</th>
                <th className="py-2">Status</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {suppliers.map((sup) => (
                <tr key={sup.id} className={selected?.id === sup.id ? 'bg-slate-50' : ''}>
                  <td className="py-2 font-medium">{sup.supplier_name}</td>
                  <td className="py-2">{sup.contact_person || '—'}</td>
                  <td className="py-2">{sup.lead_time_days ? `${sup.lead_time_days}d` : 'UNAVAILABLE'}</td>
                  <td className="py-2">{sup.is_active ? 'Active' : 'Inactive'}</td>
                  <td className="py-2 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => setSelected(sup)}
                      className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      Mappings
                    </button>
                    <RelatedModulesMenu entityType="supplier" entityId={sup.id} />
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(sup.id)
                        setName(sup.supplier_name)
                        setContact(sup.contact_person ?? '')
                        setEmail(sup.email ?? '')
                        setPhone(sup.phone ?? '')
                        setLeadTime(sup.lead_time_days ? String(sup.lead_time_days) : '')
                      }}
                      className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleToggleStatus(sup)}
                      className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      {sup.is_active ? 'Deactivate' : 'Reactivate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && <SupplierProductsPanel supplier={selected} workspace={activeWorkspace} />}
    </div>
  )
}
