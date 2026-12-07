import { useEffect, useState } from 'react'
import { Button, ConfirmDialog, Input, StatusBadge } from '@/components/shared'
import type { StatusVariant } from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import { formatM18ApiError, m18Api } from '../services/m18Api'
import type { DispatchLabel, PackingSlip, Shipment, ShippingStatus } from '../types'

interface Props {
  shipment: Shipment
  workspace: WorkspaceId
  readOnly: boolean
  onUpdated: (shipment: Shipment) => void
  onClose: () => void
}

const STATUS_BADGE: Record<ShippingStatus, StatusVariant> = {
  pending: 'warning',
  packed: 'info',
  dispatched: 'default',
  delivered: 'success',
  cancelled: 'danger',
}

export function ShipmentDetailDrawer({
  shipment,
  workspace,
  readOnly,
  onUpdated,
  onClose,
}: Props) {
  const [trackingInput, setTrackingInput] = useState(shipment.internal_tracking_ref ?? '')
  const [notesInput, setNotesInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [activeSlip, setActiveSlip] = useState<PackingSlip | null>(
    shipment.packing_slips[0] ?? null
  )
  const [label, setLabel] = useState<DispatchLabel | null>(null)

  useEffect(() => {
    setTrackingInput(shipment.internal_tracking_ref ?? '')
    setNotesInput('')
    setError(null)
    setConfirmCancel(false)
    setActiveSlip(shipment.packing_slips[0] ?? null)
    setLabel(null)
  }, [shipment.id])

  const transitionTo = async (target: ShippingStatus) => {
    setBusy(true)
    setError(null)
    try {
      const updated = await m18Api.updateShipmentStatus(
        shipment.id,
        {
          shipping_status: target,
          internal_tracking_ref: trackingInput.trim() || undefined,
          notes: notesInput.trim() || undefined,
        },
        workspace
      )
      setNotesInput('')
      onUpdated(updated)
    } catch (err) {
      setError(formatM18ApiError(err))
    } finally {
      setBusy(false)
      setConfirmCancel(false)
    }
  }

  const handleGenerateSlip = async () => {
    setBusy(true)
    setError(null)
    try {
      const slip = await m18Api.generatePackingSlip(shipment.id, {}, workspace)
      setActiveSlip(slip)
      const refreshed = await m18Api.getShipment(shipment.id, workspace)
      onUpdated(refreshed)
    } catch (err) {
      setError(formatM18ApiError(err))
    } finally {
      setBusy(false)
    }
  }

  const handleLoadLabel = async () => {
    setBusy(true)
    setError(null)
    try {
      const data = await m18Api.getDispatchLabel(shipment.id, workspace)
      setLabel(data)
    } catch (err) {
      setError(formatM18ApiError(err))
    } finally {
      setBusy(false)
    }
  }

  const canCancel = shipment.shipping_status === 'pending' || shipment.shipping_status === 'packed'

  return (
    <div className="nx-fade-in space-y-5 rounded-xl border border-slate-200/90 bg-white p-5 shadow-card dark:border-slate-800/90 dark:bg-[#111a2e]">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200/80 pb-3 dark:border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">{shipment.shipment_number}</h3>
            <StatusBadge variant={STATUS_BADGE[shipment.shipping_status]}>
              {shipment.shipping_status.toUpperCase()}
            </StatusBadge>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Order: {shipment.order_number ?? `#${shipment.order_id}`}
            {shipment.order_fulfillment_id ? ` · Fulfillment #${shipment.order_fulfillment_id}` : ''}
            {shipment.invoice_id ? ` · Invoice #${shipment.invoice_id}` : ' · No Invoice Linked'}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onClose} className="print:hidden">
          Close
        </Button>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="font-semibold text-slate-700">Frozen Shipping Address Snapshot</div>
          <div className="mt-1 text-slate-900">{shipment.shipping_address}</div>
        </div>
        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
          <div>
            <span className="font-semibold text-slate-700">Delivery Method:</span>{' '}
            {shipment.delivery_method}
          </div>
          <div>
            <span className="font-semibold text-slate-700">Internal Tracking Ref:</span>{' '}
            {shipment.internal_tracking_ref || '—'}
          </div>
        </div>
      </div>

      {!readOnly && shipment.shipping_status !== 'delivered' && shipment.shipping_status !== 'cancelled' && (
        <div className="rounded border border-slate-200 p-3 space-y-3 print:hidden">
          <div className="text-xs font-semibold text-slate-800">Status & Milestone Controls</div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <Input
              label="Internal Tracking Ref"
              placeholder="Optional on dispatch"
              value={trackingInput}
              onChange={(e) => setTrackingInput(e.target.value)}
            />
            <Input
              label="Milestone Notes"
              placeholder="Optional event note"
              value={notesInput}
              onChange={(e) => setNotesInput(e.target.value)}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            {shipment.shipping_status === 'pending' && (
              <Button size="sm" onClick={() => void transitionTo('packed')} disabled={busy}>
                Mark Packed
              </Button>
            )}
            {shipment.shipping_status === 'packed' && (
              <Button size="sm" onClick={() => void transitionTo('dispatched')} disabled={busy}>
                Record Dispatch
              </Button>
            )}
            {shipment.shipping_status === 'dispatched' && (
              <Button size="sm" onClick={() => void transitionTo('delivered')} disabled={busy}>
                Confirm Delivery
              </Button>
            )}
            {canCancel && (
              <Button
                size="sm"
                variant="danger"
                onClick={() => setConfirmCancel(true)}
                disabled={busy}
              >
                Cancel Shipment
              </Button>
            )}
          </div>
        </div>
      )}

      <div>
        <h4 className="mb-2 text-sm font-semibold text-slate-900">Parcel Items</h4>
        <table className="w-full text-left text-xs border border-slate-200">
          <thead className="border-b bg-slate-50 text-slate-600">
            <tr>
              <th className="px-3 py-2">SKU</th>
              <th className="px-3 py-2">Description</th>
              <th className="px-3 py-2">Quantity</th>
              <th className="px-3 py-2">Base UoM Qty</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {shipment.items.map((item) => (
              <tr key={item.id}>
                <td className="px-3 py-2 font-medium">{item.stock_code ?? `#${item.order_item_id}`}</td>
                <td className="px-3 py-2">{item.description ?? '—'}</td>
                <td className="px-3 py-2">
                  {item.quantity} {item.uom_code ?? ''}
                </td>
                <td className="px-3 py-2">{item.base_uom_quantity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap gap-2 print:hidden">
        {!readOnly && shipment.shipping_status !== 'cancelled' && (
          <Button size="sm" variant="outline" onClick={() => void handleGenerateSlip()} disabled={busy}>
            Generate Packing Slip
          </Button>
        )}
        {shipment.shipping_status !== 'cancelled' && (
          <Button size="sm" variant="outline" onClick={() => void handleLoadLabel()} disabled={busy}>
            View Internal Dispatch Label
          </Button>
        )}
      </div>

      {shipment.packing_slips.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-slate-900">Packing Slip History</h4>
          <div className="flex flex-wrap gap-2">
            {shipment.packing_slips.map((ps) => (
              <button
                key={ps.id}
                type="button"
                onClick={() => setActiveSlip(ps)}
                className={`rounded border px-2.5 py-1 text-xs ${
                  activeSlip?.id === ps.id ? 'border-slate-900 bg-slate-900 text-white' : 'bg-white'
                }`}
              >
                {ps.slip_number} (Rev {ps.revision_no})
              </button>
            ))}
          </div>
          {activeSlip && (
            <div className="rounded border border-slate-300 bg-white p-4 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-slate-900">
                  PACKING SLIP: {activeSlip.slip_number} (Revision {activeSlip.revision_no})
                </div>
                <Button size="sm" variant="outline" onClick={() => window.print()} className="print:hidden">
                  Print Packing Slip
                </Button>
              </div>
              <div>Shipment: {shipment.shipment_number} · Order: {shipment.order_number}</div>
              <div>Destination: {shipment.shipping_address}</div>
            </div>
          )}
        </div>
      )}

      {label && (
        <div className="rounded border-2 border-dashed border-slate-400 bg-slate-50 p-4 text-xs space-y-1">
          <div className="flex items-center justify-between">
            <div className="font-bold uppercase tracking-wide text-slate-900">
              Internal Dispatch Routing Label (EXCL-02)
            </div>
            <Button size="sm" variant="outline" onClick={() => window.print()} className="print:hidden">
              Print Label
            </Button>
          </div>
          <div>Shipment: <span className="font-semibold">{label.shipment_number}</span></div>
          <div>Order: <span className="font-semibold">{label.order_number}</span></div>
          <div>Method: {label.delivery_method}</div>
          <div>Tracking Ref: {label.internal_tracking_ref || 'Internal Unassigned'}</div>
          <div>Destination: {label.shipping_address}</div>
        </div>
      )}

      <div>
        <h4 className="mb-2 text-sm font-semibold text-slate-900">Shipment Event Timeline</h4>
        <ul className="space-y-1.5 text-xs">
          {shipment.events.map((ev) => (
            <li key={ev.id} className="flex items-center justify-between rounded border px-3 py-1.5">
              <div>
                <span className="font-semibold uppercase">{ev.status}</span>
                {ev.notes ? ` — ${ev.notes}` : ''}
              </div>
              <span className="text-slate-500">{ev.event_at}</span>
            </li>
          ))}
        </ul>
      </div>

      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() => void transitionTo('cancelled')}
        title="Cancel Shipment"
        message={`Cancel ${shipment.shipment_number}? Cancelled shipments release their quantities back to the shippable pool and cannot be resumed.`}
        confirmLabel="Cancel Shipment"
        danger
        loading={busy}
      />
    </div>
  )
}
