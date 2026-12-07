import { useEffect, useState } from 'react'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { formatM05ApiError, m05Api } from './services/m05Api'
import type { Order } from './types'

// M05 Order Management: manages customer orders from draft to confirmation (reserving stock),
// partial or full fulfillment, and cancellation via /api/v1/orders.
export function M05Page() {
  const { activeWorkspace } = useWorkspace()
  const [orders, setOrders] = useState<Order[]>([])
  const [selected, setSelected] = useState<Order | null>(null)
  const [statusFilter, setStatusFilter] = useState('')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [customerId, setCustomerId] = useState('')
  const [productId, setProductId] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [demandType, setDemandType] = useState<'recurring_replenishment' | 'one_time_bulk' | 'contract' | 'tender'>('recurring_replenishment')

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await m05Api.listOrders(
        { order_status: statusFilter || undefined, search: search || undefined },
        activeWorkspace
      )
      setOrders(res.items)
      if (selected) {
        setSelected(res.items.find((o) => o.id === selected.id) ?? null)
      }
    } catch (err) {
      setError(formatM05ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [statusFilter])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await m05Api.createOrder(
        {
          customer_id: Number(customerId),
          order_demand_type: demandType,
          items: [{ product_id: Number(productId), quantity }],
        },
        activeWorkspace
      )
      setCustomerId('')
      setProductId('')
      setQuantity('1')
      await load()
    } catch (err) {
      setError(formatM05ApiError(err))
    }
  }

  const runAction = async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
      await load()
    } catch (err) {
      setError(formatM05ApiError(err))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">M05 — Order Management</h2>
          <p className="text-sm text-slate-500">Draft orders, stock reservation, idempotent partial fulfilment, and reversals.</p>
        </div>
        <div className="flex items-center gap-2">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border px-2 py-1.5 text-sm">
            <option value="">All Statuses</option>
            <option value="draft">Draft</option>
            <option value="confirmed">Confirmed</option>
            <option value="partially_fulfilled">Partially Fulfilled</option>
            <option value="fulfilled">Fulfilled</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <input type="text" placeholder="Order #..." value={search} onChange={(e) => setSearch(e.target.value)} className="rounded border px-3 py-1.5 text-sm" />
          <button type="button" onClick={() => void load()} className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white">Filter</button>
        </div>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      <form onSubmit={handleCreate} className="grid grid-cols-1 gap-2 rounded-lg border bg-white p-4 sm:grid-cols-5">
        <input type="number" min={1} required placeholder="Customer ID" value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" min={1} required placeholder="Product ID" value={productId} onChange={(e) => setProductId(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <input type="number" step="0.0001" min="0.0001" required placeholder="Quantity" value={quantity} onChange={(e) => setQuantity(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
        <select value={demandType} onChange={(e) => setDemandType(e.target.value as typeof demandType)} className="rounded border px-2 py-1.5 text-sm">
          <option value="recurring_replenishment">Recurring</option>
          <option value="one_time_bulk">One-Time Bulk</option>
          <option value="contract">Contract</option>
          <option value="tender">Tender</option>
        </select>
        <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 text-sm font-medium text-white">Create Draft Order</button>
      </form>

      <div className="rounded-lg border bg-white p-4">
        {loading ? (
          <p className="text-sm text-slate-500">Loading orders...</p>
        ) : orders.length === 0 ? (
          <p className="text-sm text-slate-500">No orders found.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2">Order #</th>
                <th className="py-2">Demand Type</th>
                <th className="py-2">Status</th>
                <th className="py-2">Subtotal</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {orders.map((ord) => (
                <tr key={ord.id}>
                  <td className="py-2 font-medium">{ord.order_number}</td>
                  <td className="py-2">{ord.order_demand_type}</td>
                  <td className="py-2">{ord.order_status}</td>
                  <td className="py-2">{ord.currency_code} {ord.subtotal}</td>
                  <td className="py-2 text-right space-x-2">
                    <button type="button" onClick={() => setSelected(ord)} className="rounded border px-2 py-1 text-xs">Details</button>
                    {ord.order_status === 'draft' && (
                      <button type="button" onClick={() => void runAction(() => m05Api.confirmOrder(ord.id, activeWorkspace))} className="rounded bg-slate-900 px-2 py-1 text-xs text-white">
                        Confirm
                      </button>
                    )}
                    {(ord.order_status === 'confirmed' || ord.order_status === 'partially_fulfilled') && ord.items[0] && (
                      <button
                        type="button"
                        onClick={() =>
                          void runAction(() =>
                            m05Api.fulfillOrder(
                              ord.id,
                              {
                                idempotency_key: `ui-ful-${ord.id}-${Date.now()}`,
                                items: ord.items
                                  .filter((it) => Number(it.quantity) > Number(it.fulfilled_quantity))
                                  .map((it) => ({
                                    order_item_id: it.id,
                                    quantity_fulfilled: String(Number(it.quantity) - Number(it.fulfilled_quantity)),
                                  })),
                              },
                              activeWorkspace
                            )
                          )
                        }
                        className="rounded border px-2 py-1 text-xs"
                      >
                        Fulfill Remaining
                      </button>
                    )}
                    {(ord.order_status === 'draft' || ord.order_status === 'confirmed') && (
                      <button
                        type="button"
                        onClick={() => void runAction(() => m05Api.cancelOrder(ord.id, 'Cancelled in UI', activeWorkspace))}
                        className="rounded border border-red-200 px-2 py-1 text-xs text-red-700"
                      >
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && (
        <div className="rounded-lg border bg-white p-4 space-y-2 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-slate-900">Order {selected.order_number} — Items & Fulfillments</h3>
            <RelatedModulesMenu entityType="order" entityId={selected.id} />
          </div>
          <div className="text-xs text-slate-600">
            Items: {selected.items.length} | Fulfillments: {selected.fulfillments.length}
          </div>
          {selected.fulfillments.map((f) => (
            <div key={f.id} className="flex items-center justify-between rounded border px-3 py-1.5 text-xs">
              <span>{f.fulfillment_number} ({f.fulfillment_status})</span>
              {f.fulfillment_status === 'completed' && (
                <button
                  type="button"
                  onClick={() =>
                    void runAction(() =>
                      m05Api.reverseFulfillment(
                        selected.id,
                        f.id,
                        { idempotency_key: `ui-rev-${f.id}-${Date.now()}`, reason: 'Reversed in UI' },
                        activeWorkspace
                      )
                    )
                  }
                  className="rounded border border-red-200 px-2 py-0.5 text-red-700"
                >
                  Reverse Batch
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
