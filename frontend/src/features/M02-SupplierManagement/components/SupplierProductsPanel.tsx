import { useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import { formatM02ApiError, m02Api } from '../services/m02Api'
import type { Supplier, SupplierProduct } from '../types'

interface Props {
  supplier: Supplier
  workspace: WorkspaceId
}

export function SupplierProductsPanel({ supplier, workspace }: Props) {
  const [mappings, setMappings] = useState<SupplierProduct[]>([])
  const [includeInactive, setIncludeInactive] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [productId, setProductId] = useState('')
  const [price, setPrice] = useState('')
  const [leadTime, setLeadTime] = useState('')
  const [moq, setMoq] = useState('1.0000')
  const [isPreferred, setIsPreferred] = useState(false)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await m02Api.listSupplierProducts(supplier.id, includeInactive, workspace)
      setMappings(data)
    } catch (err) {
      setError(formatM02ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [supplier.id, includeInactive, workspace])

  const handleAddMapping = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await m02Api.createSupplierProduct(
        supplier.id,
        {
          product_id: Number(productId),
          purchase_price: price,
          lead_time_days: leadTime ? Number(leadTime) : undefined,
          minimum_order_quantity: moq || '1.0000',
          is_preferred: isPreferred,
        },
        workspace
      )
      setProductId('')
      setPrice('')
      setLeadTime('')
      setIsPreferred(false)
      await load()
    } catch (err) {
      setError(formatM02ApiError(err))
    }
  }

  const toggleStatus = async (row: SupplierProduct) => {
    setError(null)
    try {
      await m02Api.setSupplierProductStatus(supplier.id, row.id, !row.is_active, workspace)
      await load()
    } catch (err) {
      setError(formatM02ApiError(err))
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-slate-900">
            Supplier-Product Mappings — {supplier.supplier_name}
          </h3>
          <p className="text-xs text-slate-500">
            Supplier default lead time: {supplier.lead_time_days ? `${supplier.lead_time_days}d` : 'UNAVAILABLE'}
          </p>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => setIncludeInactive(e.target.checked)}
          />
          Show historical inactive rows
        </label>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}

      <form onSubmit={handleAddMapping} className="grid grid-cols-1 gap-2 sm:grid-cols-6 items-end">
        <input
          type="number"
          min={1}
          required
          placeholder="Product ID"
          value={productId}
          onChange={(e) => setProductId(e.target.value)}
          className="rounded border px-2 py-1.5 text-sm"
        />
        <input
          type="number"
          step="0.01"
          min={0}
          required
          placeholder="Price (INR)"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          className="rounded border px-2 py-1.5 text-sm"
        />
        <input
          type="number"
          min={1}
          max={365}
          placeholder="Lead Days"
          value={leadTime}
          onChange={(e) => setLeadTime(e.target.value)}
          className="rounded border px-2 py-1.5 text-sm"
        />
        <input
          type="number"
          step="0.0001"
          min="0.0001"
          placeholder="MOQ"
          value={moq}
          onChange={(e) => setMoq(e.target.value)}
          className="rounded border px-2 py-1.5 text-sm"
        />
        <label className="flex items-center gap-1.5 text-xs text-slate-700">
          <input type="checkbox" checked={isPreferred} onChange={(e) => setIsPreferred(e.target.checked)} />
          Preferred
        </label>
        <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800">
          Map Product
        </button>
      </form>

      {loading ? (
        <p className="text-xs text-slate-500">Loading mappings...</p>
      ) : mappings.length === 0 ? (
        <p className="text-xs text-slate-500">No supplier-product mappings recorded.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2">Product ID</th>
                <th className="py-2">Price (INR)</th>
                <th className="py-2">Lead Time</th>
                <th className="py-2">MOQ</th>
                <th className="py-2">Preferred</th>
                <th className="py-2">Status</th>
                <th className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {mappings.map((m) => (
                <tr key={m.id}>
                  <td className="py-2 font-medium">#{m.product_id}</td>
                  <td className="py-2">INR {m.purchase_price}</td>
                  <td className="py-2">{m.lead_time_days ? `${m.lead_time_days}d` : 'Fallback / UNAVAILABLE'}</td>
                  <td className="py-2">{m.minimum_order_quantity} {m.uom_code}</td>
                  <td className="py-2">{m.is_preferred ? 'Preferred' : '—'}</td>
                  <td className="py-2">{m.is_active ? 'Active' : 'Closed'}</td>
                  <td className="py-2 text-right">
                    <button
                      type="button"
                      onClick={() => void toggleStatus(m)}
                      className="rounded border px-2 py-0.5 text-xs hover:bg-slate-50"
                    >
                      {m.is_active ? 'Deactivate' : 'Reactivate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
