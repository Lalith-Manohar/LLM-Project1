import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import type { Customer } from '../types'

interface CustomerDetailDrawerProps {
  customer: Customer | null
  loading: boolean
  onClose: () => void
  onEdit: (customer: Customer) => void
}

export function CustomerDetailDrawer({
  customer,
  loading,
  onClose,
  onEdit,
}: CustomerDetailDrawerProps) {
  if (!customer && !loading) return null

  return (
    <div className="fixed inset-y-0 right-0 z-40 w-full max-w-md border-l bg-white p-5 shadow-xl overflow-y-auto">
      <div className="mb-4 flex items-center justify-between border-b pb-3">
        <h3 className="text-lg font-semibold text-slate-900">Customer Details</h3>
        <div className="flex items-center gap-2">
          {customer && <RelatedModulesMenu entityType="customer" entityId={customer.id} />}
          <button
            type="button"
            onClick={onClose}
            className="rounded border px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
          >
            Close
          </button>
        </div>
      </div>

      {loading && !customer ? (
        <p className="text-sm text-slate-500">Loading customer profile...</p>
      ) : customer ? (
        <div className="space-y-4 text-sm">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-base font-semibold text-slate-900">{customer.customer_name}</p>
              <p className="font-mono text-xs text-slate-500">
                ID #{customer.id}
                {customer.uci_customer_ref ? ` · Ref: ${customer.uci_customer_ref}` : ''}
              </p>
            </div>
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                customer.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
              }`}
            >
              {customer.is_active ? 'Active' : 'Inactive'}
            </span>
          </div>

          <div className="space-y-1 rounded border bg-slate-50 p-3 text-xs text-slate-700">
            <p><span className="font-medium">Email:</span> {customer.email || '—'}</p>
            <p><span className="font-medium">Phone:</span> {customer.phone || '—'}</p>
            <p><span className="font-medium">Billing Address:</span> {customer.billing_address}</p>
            <p><span className="font-medium">Shipping Address:</span> {customer.shipping_address || '—'}</p>
            <p>
              <span className="font-medium">Location:</span> {customer.city}
              {customer.state ? `, ${customer.state}` : ''} {customer.postal_code}, {customer.country}
            </p>
          </div>

          <div>
            <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Financial Activity (Currency-Separated)
            </h4>
            <p className="mb-2 text-[11px] text-slate-500">
              Completed Sales (realized transactions) and Billed Invoices (net of credit notes) are separate views and must not be added together.
            </p>
            {!customer.spending_summary || customer.spending_summary.length === 0 ? (
              <p className="rounded border p-3 text-xs text-slate-500">
                No completed sales or invoices recorded yet.
              </p>
            ) : (
              <div className="space-y-2">
                {customer.spending_summary.map((s) => (
                  <div key={s.currency_code} className="rounded border p-3 text-xs">
                    <div className="mb-1 font-semibold text-slate-900">{s.currency_code}</div>
                    <div className="flex justify-between text-slate-600">
                      <span>Completed Sales ({s.sales_count})</span>
                      <span className="font-mono">{s.currency_code} {s.total_sales_amount}</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Billed Invoices ({s.invoice_count})</span>
                      <span className="font-mono">{s.currency_code} {s.total_invoiced_amount}</span>
                    </div>
                    {s.net_invoiced_amount !== undefined && (
                      <div className="flex justify-between text-slate-700 font-medium">
                        <span>Net Invoiced (after credit notes)</span>
                        <span className="font-mono">{s.currency_code} {s.net_invoiced_amount}</span>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="pt-2">
            <button
              type="button"
              onClick={() => onEdit(customer)}
              className="w-full rounded bg-slate-900 px-3 py-2 text-sm font-medium text-white"
            >
              Edit Profile
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
