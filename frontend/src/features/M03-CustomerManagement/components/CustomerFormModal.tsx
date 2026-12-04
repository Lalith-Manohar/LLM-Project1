import { useEffect, useState } from 'react'
import type { Customer, CustomerCreatePayload, CustomerUpdatePayload } from '../types'

interface CustomerFormModalProps {
  open: boolean
  customer: Customer | null
  saving: boolean
  error: string | null
  onClose: () => void
  onSubmit: (payload: CustomerCreatePayload | CustomerUpdatePayload) => Promise<void>
}

export function CustomerFormModal({
  open,
  customer,
  saving,
  error,
  onClose,
  onSubmit,
}: CustomerFormModalProps) {
  const isEdit = customer !== null
  const isWalkInGuest = customer?.uci_customer_ref === 'NEXORA_WALK_IN_GUEST'

  const [customerName, setCustomerName] = useState('')
  const [uciRef, setUciRef] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [billingAddress, setBillingAddress] = useState('')
  const [shippingAddress, setShippingAddress] = useState('')
  const [city, setCity] = useState('')
  const [state, setState] = useState('')
  const [postalCode, setPostalCode] = useState('')
  const [country, setCountry] = useState('India')

  useEffect(() => {
    if (!open) return
    if (customer) {
      setCustomerName(customer.customer_name)
      setUciRef(customer.uci_customer_ref ?? '')
      setEmail(customer.email ?? '')
      setPhone(customer.phone ?? '')
      setBillingAddress(customer.billing_address)
      setShippingAddress(customer.shipping_address ?? '')
      setCity(customer.city)
      setState(customer.state ?? '')
      setPostalCode(customer.postal_code)
      setCountry(customer.country || 'India')
    } else {
      setCustomerName('')
      setUciRef('')
      setEmail('')
      setPhone('')
      setBillingAddress('')
      setShippingAddress('')
      setCity('')
      setState('')
      setPostalCode('')
      setCountry('India')
    }
  }, [open, customer])

  if (!open) return null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const emptyOpt = isEdit ? null : undefined
    const payload: CustomerCreatePayload | CustomerUpdatePayload = {
      billing_address: billingAddress,
      shipping_address: shippingAddress.trim() || emptyOpt,
      city,
      state: state.trim() || emptyOpt,
      postal_code: postalCode,
      country: country.trim() || 'India',
      email: email.trim() || emptyOpt,
      phone: phone.trim() || emptyOpt,
    }
    if (!isWalkInGuest) {
      payload.customer_name = customerName
      payload.uci_customer_ref = uciRef.trim() || emptyOpt
    }
    await onSubmit(payload)
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-2xl rounded-lg border bg-white p-5 shadow-xl">
        <div className="mb-4 flex items-center justify-between border-b pb-3">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">
              {isEdit ? `Edit Customer #${customer.id}` : 'Add Customer'}
            </h3>
            {isWalkInGuest && (
              <p className="text-xs text-amber-700">
                Walk-In Guest identity fields are protected; only contact and address fields can be updated.
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded border px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-100"
          >
            Close
          </button>
        </div>

        {error && (
          <div className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-xs font-medium text-slate-700">
            Customer Name *
            <input
              required
              disabled={isWalkInGuest}
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm disabled:bg-slate-100"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            UCI Customer Ref
            <input
              disabled={isWalkInGuest}
              value={uciRef}
              onChange={(e) => setUciRef(e.target.value)}
              placeholder="Optional legacy ref"
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm disabled:bg-slate-100"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Phone
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700 sm:col-span-2">
            Billing Address *
            <input
              required
              value={billingAddress}
              onChange={(e) => setBillingAddress(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700 sm:col-span-2">
            Shipping Address
            <input
              value={shippingAddress}
              onChange={(e) => setShippingAddress(e.target.value)}
              placeholder="Optional (defaults to billing if omitted)"
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            City *
            <input
              required
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            State
            <input
              value={state}
              onChange={(e) => setState(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Postal Code *
            <input
              required
              value={postalCode}
              onChange={(e) => setPostalCode(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Country *
            <input
              required
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm"
            />
          </label>

          <div className="mt-2 flex justify-end gap-2 sm:col-span-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded border px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {saving ? 'Saving...' : isEdit ? 'Save Changes' : 'Create Customer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
