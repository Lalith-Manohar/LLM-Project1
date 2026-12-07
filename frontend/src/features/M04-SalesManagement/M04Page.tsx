import { useEffect, useState } from 'react'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { formatM04ApiError, m04Api } from './services/m04Api'
import type { Sale, SalesSummary } from './types'

// M04 Sales Management: displays sales summaries and transaction lists while keeping
// live operational INR sales strictly separated from historical UCI GBP baseline sales.
export function M04Page() {
  const { activeWorkspace } = useWorkspace()
  const [sales, setSales] = useState<Sale[]>([])
  const [summary, setSummary] = useState<SalesSummary | null>(null)
  const [sourceOrigin, setSourceOrigin] = useState<'operational' | 'uci_historical'>('operational')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [productId, setProductId] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [taxRate, setTaxRate] = useState('18.00')
  const [customerId, setCustomerId] = useState('')
  const [reversingId, setReversingId] = useState<number | null>(null)
  const [reverseReason, setReverseReason] = useState('')

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const [listRes, sumRes] = await Promise.all([
        m04Api.listSales({ source_origin: sourceOrigin, search: search || undefined }, activeWorkspace),
        m04Api.getSummary(sourceOrigin, activeWorkspace),
      ])
      setSales(listRes.items)
      setSummary(sumRes)
    } catch (err) {
      setError(formatM04ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [sourceOrigin])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await m04Api.createSale(
        {
          customer_id: customerId ? Number(customerId) : undefined,
          country: 'India',
          tax_rate: taxRate || '0.00',
          items: [{ product_id: Number(productId), quantity }],
        },
        activeWorkspace
      )
      setProductId('')
      setQuantity('1')
      await load()
    } catch (err) {
      setError(formatM04ApiError(err))
    }
  }

  const handleReverse = async () => {
    if (!reversingId || !reverseReason.trim()) return
    setError(null)
    try {
      await m04Api.reverseSale(reversingId, reverseReason.trim(), activeWorkspace)
      setReversingId(null)
      setReverseReason('')
      await load()
    } catch (err) {
      setError(formatM04ApiError(err))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">M04 — Sales Management</h2>
          <p className="text-sm text-slate-500">Operational INR sales capture, UCI GBP isolation, and Tier 1 reversals.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={sourceOrigin}
            onChange={(e) => setSourceOrigin(e.target.value as 'operational' | 'uci_historical')}
            className="rounded border px-2 py-1.5 text-sm"
          >
            <option value="operational">Operational (INR)</option>
            <option value="uci_historical">UCI Historical (GBP)</option>
          </select>
          <input
            type="text"
            placeholder="Search invoice..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rounded border px-3 py-1.5 text-sm"
          />
          <button type="button" onClick={() => void load()} className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white">
            Filter
          </button>
        </div>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border bg-white p-3">
            <div className="text-xs text-slate-500">Transactions</div>
            <div className="text-lg font-semibold">{summary.transaction_count}</div>
          </div>
          <div className="rounded-lg border bg-white p-3">
            <div className="text-xs text-slate-500">Gross Units</div>
            <div className="text-lg font-semibold">{summary.gross_units}</div>
          </div>
          <div className="rounded-lg border bg-white p-3">
            <div className="text-xs text-slate-500">Net Units</div>
            <div className="text-lg font-semibold">{summary.net_units}</div>
          </div>
          <div className="rounded-lg border bg-white p-3">
            <div className="text-xs text-slate-500">Net Revenue ({summary.currency_code})</div>
            <div className="text-lg font-semibold">{summary.currency_code} {summary.net_revenue}</div>
          </div>
        </div>
      )}

      {sourceOrigin === 'operational' && (
        <form onSubmit={handleCreate} className="grid grid-cols-1 gap-2 rounded-lg border bg-white p-4 sm:grid-cols-5">
          <input type="number" min={1} required placeholder="Product ID" value={productId} onChange={(e) => setProductId(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
          <input type="number" step="0.0001" min="0.0001" required placeholder="Quantity" value={quantity} onChange={(e) => setQuantity(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
          <input type="number" min={1} placeholder="Customer ID (opt)" value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
          <input type="number" step="0.01" min={0} max={100} placeholder="Tax %" value={taxRate} onChange={(e) => setTaxRate(e.target.value)} className="rounded border px-2 py-1.5 text-sm" />
          <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 text-sm font-medium text-white">Record Direct Sale</button>
        </form>
      )}

      {reversingId !== null && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3">
          <span className="text-sm font-medium text-amber-900">Reverse Sale #{reversingId}:</span>
          <input
            type="text"
            placeholder="Reversal reason (required)"
            value={reverseReason}
            onChange={(e) => setReverseReason(e.target.value)}
            className="flex-1 rounded border px-2 py-1 text-sm"
          />
          <button type="button" onClick={() => void handleReverse()} className="rounded bg-red-600 px-3 py-1 text-xs font-medium text-white">
            Confirm Reversal
          </button>
          <button type="button" onClick={() => setReversingId(null)} className="rounded border bg-white px-2 py-1 text-xs">
            Cancel
          </button>
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        {loading ? (
          <p className="text-sm text-slate-500">Loading sales...</p>
        ) : sales.length === 0 ? (
          <p className="text-sm text-slate-500">No sales found.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b text-slate-500">
              <tr>
                <th className="py-2">Invoice</th>
                <th className="py-2">Stream</th>
                <th className="py-2">Status</th>
                <th className="py-2">Total</th>
                <th className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {sales.map((s) => (
                <tr key={s.id}>
                  <td className="py-2 font-medium">{s.invoice_number}</td>
                  <td className="py-2">{s.transaction_type}</td>
                  <td className="py-2">{s.status}</td>
                  <td className="py-2">{s.currency_code} {s.total_amount}</td>
                  <td className="py-2 text-right">
                    {s.source_origin === 'operational' && s.status === 'completed' && s.transaction_type === 'standard' && (
                      <button
                        type="button"
                        onClick={() => setReversingId(s.id)}
                        className="rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50"
                      >
                        Reverse
                      </button>
                    )}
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
