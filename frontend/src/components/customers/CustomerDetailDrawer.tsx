import React from 'react'
import { CustomerResponse } from '../../types/customer'

interface CustomerDetailDrawerProps {
  customer: CustomerResponse
  statusBusy: boolean
  errorMsg: string | null
  onClose: () => void
  onEdit: (customer: CustomerResponse) => void
  onToggleStatus: (customer: CustomerResponse) => void
}

export const CustomerDetailDrawer: React.FC<CustomerDetailDrawerProps> = ({
  customer,
  statusBusy,
  errorMsg,
  onClose,
  onEdit,
  onToggleStatus,
}) => {
  return (
    <div className="m03-overlay" role="dialog" aria-modal="true" aria-labelledby="m03-detail-title">
      <div className="m03-drawer">
        <div className="m03-modal-header">
          <div>
            <h3 id="m03-detail-title">{customer.customer_name}</h3>
            <span className={`m03-status-badge ${customer.is_active ? 'active' : 'inactive'}`}>
              {customer.is_active ? 'Active' : 'Inactive'}
            </span>
          </div>
          <button type="button" className="m03-btn-icon" onClick={onClose} aria-label="Close details">
            ✕
          </button>
        </div>

        <div className="m03-drawer-body">
          {errorMsg && <div className="m03-alert-error" role="alert">{errorMsg}</div>}

          <div className="m03-detail-section">
            <h4>Profile &amp; Contact</h4>
            <dl className="m03-dl">
              <dt>Customer ID</dt>
              <dd>#{customer.id}</dd>
              <dt>UCI Reference</dt>
              <dd>{customer.uci_customer_ref || '—'}</dd>
              <dt>Email</dt>
              <dd>{customer.email || '—'}</dd>
              <dt>Phone</dt>
              <dd>{customer.phone || '—'}</dd>
            </dl>
          </div>

          <div className="m03-detail-section">
            <h4>Billing Address</h4>
            <p className="m03-address-block">
              {customer.billing_address}
              <br />
              {customer.city}
              {customer.state ? `, ${customer.state}` : ''} — {customer.postal_code}
              <br />
              {customer.country}
            </p>
          </div>

          <div className="m03-detail-section">
            <h4>Shipping Address</h4>
            <p className="m03-address-block">
              {customer.shipping_address || 'Same as billing address'}
            </p>
          </div>

          <div className="m03-detail-section">
            <h4>Record Metadata</h4>
            <dl className="m03-dl">
              <dt>Workspace</dt>
              <dd>{customer.selected_workspace || '—'}</dd>
              <dt>Action Source</dt>
              <dd>{customer.action_source || '—'}</dd>
              <dt>Created</dt>
              <dd>{new Date(customer.created_at).toLocaleString()}</dd>
              <dt>Updated</dt>
              <dd>{new Date(customer.updated_at).toLocaleString()}</dd>
            </dl>
          </div>
        </div>

        <div className="m03-modal-actions">
          <button
            type="button"
            className="m03-btn-secondary"
            onClick={() => onEdit(customer)}
            disabled={statusBusy}
          >
            Edit Profile
          </button>
          <button
            type="button"
            className={customer.is_active ? 'm03-btn-warn' : 'm03-btn-primary'}
            onClick={() => onToggleStatus(customer)}
            disabled={statusBusy}
          >
            {statusBusy ? 'Updating...' : customer.is_active ? 'Deactivate Customer' : 'Reactivate Customer'}
          </button>
        </div>
      </div>
    </div>
  )
}
