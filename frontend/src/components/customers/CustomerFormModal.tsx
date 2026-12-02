import React, { useEffect, useState } from 'react'
import { createCustomer, CustomerApiError, updateCustomer } from '../../services/customerApi'
import { CustomerCreate, CustomerResponse, CustomerUpdate } from '../../types/customer'

interface CustomerFormModalProps {
  customer: CustomerResponse | null
  onClose: () => void
  onSaved: (saved: CustomerResponse) => void
}

interface FormState {
  customer_name: string
  billing_address: string
  city: string
  postal_code: string
  country: string
  state: string
  phone: string
  email: string
  shipping_address: string
  uci_customer_ref: string
}

function buildInitialState(customer: CustomerResponse | null): FormState {
  if (!customer) {
    return {
      customer_name: '',
      billing_address: '',
      city: '',
      postal_code: '',
      country: 'India',
      state: '',
      phone: '',
      email: '',
      shipping_address: '',
      uci_customer_ref: '',
    }
  }
  return {
    customer_name: customer.customer_name,
    billing_address: customer.billing_address,
    city: customer.city,
    postal_code: customer.postal_code,
    country: customer.country,
    state: customer.state ?? '',
    phone: customer.phone ?? '',
    email: customer.email ?? '',
    shipping_address: customer.shipping_address ?? '',
    uci_customer_ref: customer.uci_customer_ref ?? '',
  }
}

export const CustomerFormModal: React.FC<CustomerFormModalProps> = ({
  customer,
  onClose,
  onSaved,
}) => {
  const isEdit = customer !== null
  const [form, setForm] = useState<FormState>(() => buildInitialState(customer))
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    setForm(buildInitialState(customer))
    setErrorMsg(null)
  }, [customer])

  const updateField = (field: keyof FormState, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  const toNullable = (val: string): string | null => {
    const trimmed = val.trim()
    return trimmed ? trimmed : null
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (submitting) return

    const name = form.customer_name.trim()
    const billing = form.billing_address.trim()
    const city = form.city.trim()
    const postal = form.postal_code.trim()
    const country = form.country.trim() || 'India'

    if (!name || !billing || !city || !postal) {
      setErrorMsg('Please fill in all required fields: Customer Name, Billing Address, City, and Postal Code.')
      return
    }

    setSubmitting(true)
    setErrorMsg(null)

    try {
      let saved: CustomerResponse
      if (isEdit && customer) {
        const payload: CustomerUpdate = {
          customer_name: name,
          billing_address: billing,
          city,
          postal_code: postal,
          country,
          state: toNullable(form.state),
          phone: toNullable(form.phone),
          email: toNullable(form.email),
          shipping_address: toNullable(form.shipping_address),
          uci_customer_ref: toNullable(form.uci_customer_ref),
        }
        saved = await updateCustomer(customer.id, payload)
      } else {
        const payload: CustomerCreate = {
          customer_name: name,
          billing_address: billing,
          city,
          postal_code: postal,
          country,
          state: toNullable(form.state),
          phone: toNullable(form.phone),
          email: toNullable(form.email),
          shipping_address: toNullable(form.shipping_address),
          uci_customer_ref: toNullable(form.uci_customer_ref),
        }
        saved = await createCustomer(payload)
      }
      onSaved(saved)
    } catch (err) {
      if (err instanceof CustomerApiError) {
        setErrorMsg(`[HTTP ${err.status}] ${err.message}`)
      } else {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to save customer.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="m03-overlay" role="dialog" aria-modal="true" aria-labelledby="m03-form-title">
      <div className="m03-modal">
        <div className="m03-modal-header">
          <h3 id="m03-form-title">{isEdit ? `Edit Customer #${customer?.id}` : 'Add New Customer'}</h3>
          <button type="button" className="m03-btn-icon" onClick={onClose} aria-label="Close form">
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} className="m03-form">
          {errorMsg && <div className="m03-alert-error" role="alert">{errorMsg}</div>}

          <div className="m03-form-grid">
            <div className="m03-field m03-field-full">
              <label htmlFor="m03-name">Customer Name *</label>
              <input
                id="m03-name"
                type="text"
                maxLength={150}
                value={form.customer_name}
                onChange={(e) => updateField('customer_name', e.target.value)}
                required
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-email">Email</label>
              <input
                id="m03-email"
                type="email"
                maxLength={255}
                value={form.email}
                onChange={(e) => updateField('email', e.target.value)}
                placeholder="optional"
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-phone">Phone</label>
              <input
                id="m03-phone"
                type="text"
                maxLength={50}
                value={form.phone}
                onChange={(e) => updateField('phone', e.target.value)}
                placeholder="optional"
              />
            </div>

            <div className="m03-field m03-field-full">
              <label htmlFor="m03-billing">Billing Address *</label>
              <textarea
                id="m03-billing"
                rows={2}
                value={form.billing_address}
                onChange={(e) => updateField('billing_address', e.target.value)}
                required
              />
            </div>

            <div className="m03-field m03-field-full">
              <label htmlFor="m03-shipping">Shipping Address (optional — defaults to billing if omitted)</label>
              <textarea
                id="m03-shipping"
                rows={2}
                value={form.shipping_address}
                onChange={(e) => updateField('shipping_address', e.target.value)}
                placeholder="Leave blank if same as billing address"
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-city">City *</label>
              <input
                id="m03-city"
                type="text"
                maxLength={100}
                value={form.city}
                onChange={(e) => updateField('city', e.target.value)}
                required
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-state">State (optional)</label>
              <input
                id="m03-state"
                type="text"
                maxLength={100}
                value={form.state}
                onChange={(e) => updateField('state', e.target.value)}
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-postal">Postal Code *</label>
              <input
                id="m03-postal"
                type="text"
                maxLength={20}
                value={form.postal_code}
                onChange={(e) => updateField('postal_code', e.target.value)}
                required
              />
            </div>

            <div className="m03-field">
              <label htmlFor="m03-country">Country *</label>
              <input
                id="m03-country"
                type="text"
                maxLength={100}
                value={form.country}
                onChange={(e) => updateField('country', e.target.value)}
                required
              />
            </div>

            <div className="m03-field m03-field-full">
              <label htmlFor="m03-uci-ref">UCI Customer Ref (optional historical reference)</label>
              <input
                id="m03-uci-ref"
                type="text"
                maxLength={64}
                value={form.uci_customer_ref}
                onChange={(e) => updateField('uci_customer_ref', e.target.value)}
              />
            </div>
          </div>

          <div className="m03-modal-actions">
            <button type="button" className="m03-btn-secondary" onClick={onClose} disabled={submitting}>
              Cancel
            </button>
            <button type="submit" className="m03-btn-primary" disabled={submitting}>
              {submitting ? 'Saving...' : isEdit ? 'Save Changes' : 'Create Customer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
