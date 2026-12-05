import { useEffect, useState } from 'react'
import { Button, Input, Modal } from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import { formatM18ApiError, m18Api } from '../services/m18Api'
import type { Shipment, ShippingOrderSummary } from '../types'

interface Props {
  open: boolean
  order: ShippingOrderSummary | null
  workspace: WorkspaceId
  onClose: () => void
  onCreated: (shipment: Shipment) => void
}

export function CreateShipmentModal({ open, order, workspace, onClose, onCreated }: Props) {
  const [quantities, setQuantities] = useState<Record<number, string>>({})
  const [deliveryMethod, setDeliveryMethod] = useState('Standard Delivery')
  const [trackingRef, setTrackingRef] = useState('')
  const [fulfillmentId, setFulfillmentId] = useState('')
  const [invoiceId, setInvoiceId] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!order || !open) return
    const init: Record<number, string> = {}
    for (const item of order.items) {
      init[item.order_item_id] = Number(item.remaining_to_ship) > 0 ? item.remaining_to_ship : ''
    }
    setQuantities(init)
    setDeliveryMethod('Standard Delivery')
    setTrackingRef('')
    setFulfillmentId('')
    setInvoiceId('')
    setError(null)
  }, [order, open])

  if (!order) return null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    const itemsPayload: Array<{ order_item_id: number; quantity: string }> = []
    for (const item of order.items) {
      const raw = (quantities[item.order_item_id] ?? '').trim()
      if (!raw || Number(raw) === 0) continue
      const num = Number(raw)
      if (!Number.isFinite(num) || num <= 0) {
        setError(`Quantity for ${item.stock_code} must be greater than 0.`)
        return
      }
      if (num > Number(item.remaining_to_ship)) {
        setError(
          `Quantity for ${item.stock_code} (${raw}) exceeds remaining shippable (${item.remaining_to_ship}).`
        )
        return
      }
      itemsPayload.push({ order_item_id: item.order_item_id, quantity: raw })
    }

    if (itemsPayload.length === 0) {
      setError('Enter a positive quantity for at least one order item.')
      return
    }

    setSubmitting(true)
    try {
      const created = await m18Api.createShipment(
        {
          order_id: order.order_id,
          order_fulfillment_id: fulfillmentId.trim() ? Number(fulfillmentId) : undefined,
          invoice_id: invoiceId.trim() ? Number(invoiceId) : undefined,
          delivery_method: deliveryMethod.trim() || 'Standard Delivery',
          internal_tracking_ref: trackingRef.trim() || undefined,
          items: itemsPayload,
        },
        workspace
      )
      onCreated(created)
    } catch (err) {
      setError(formatM18ApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Create Shipment — ${order.order_number}`}
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
          <div className="font-semibold text-slate-900">Customer: {order.customer_name}</div>
          <div className="mt-1">
            Destination preview:{' '}
            <span className="font-medium">
              {order.resolved_shipping_address || 'UNAVAILABLE (will be rejected)'}
            </span>
          </div>
        </div>

        {error && (
          <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            label="Delivery Method"
            value={deliveryMethod}
            onChange={(e) => setDeliveryMethod(e.target.value)}
            required
          />
          <Input
            label="Internal Tracking Ref (Optional)"
            placeholder="e.g. TRK-INT-001"
            value={trackingRef}
            onChange={(e) => setTrackingRef(e.target.value)}
          />
          <Input
            label="Order Fulfillment ID (Optional)"
            type="number"
            min={1}
            value={fulfillmentId}
            onChange={(e) => setFulfillmentId(e.target.value)}
          />
          <Input
            label="Invoice ID (Optional)"
            type="number"
            min={1}
            value={invoiceId}
            onChange={(e) => setInvoiceId(e.target.value)}
          />
        </div>

        <div className="overflow-x-auto rounded border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="border-b bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Fulfilled</th>
                <th className="px-3 py-2">Shipped</th>
                <th className="px-3 py-2">Remaining</th>
                <th className="px-3 py-2">Ship Qty</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {order.items.map((item) => (
                <tr key={item.order_item_id}>
                  <td className="px-3 py-2">
                    <div className="font-medium text-slate-900">{item.stock_code}</div>
                    <div className="text-slate-500">{item.description}</div>
                  </td>
                  <td className="px-3 py-2">
                    {item.fulfilled_quantity} {item.uom_code}
                  </td>
                  <td className="px-3 py-2">{item.shipped_quantity}</td>
                  <td className="px-3 py-2 font-medium">{item.remaining_to_ship}</td>
                  <td className="px-3 py-2 w-28">
                    <input
                      aria-label={`Ship quantity for ${item.stock_code}`}
                      type="number"
                      step="0.0001"
                      min="0"
                      max={item.remaining_to_ship}
                      value={quantities[item.order_item_id] ?? ''}
                      onChange={(e) =>
                        setQuantities((prev) => ({
                          ...prev,
                          [item.order_item_id]: e.target.value,
                        }))
                      }
                      className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" loading={submitting} disabled={submitting}>
            Create Shipment
          </Button>
        </div>
      </form>
    </Modal>
  )
}
