import { useEffect, useState, type FormEvent } from 'react'
import { Button, Input, Modal, Select } from '@/components/shared'
import type { Product } from '@/features/M01-ProductManagement/types'
import type { Supplier } from '@/features/M02-SupplierManagement/types'
import type { WorkspaceId } from '@/types/workspace'
import { createPurchaseOrder, formatM11ApiError, updatePurchaseOrder } from '../services/m11Api'
import type { PurchaseOrder, PurchaseOrderItemInput } from '../types'

interface FormLineItem {
  product_id: string
  uom_code: string
  ordered_quantity: string
  unit_cost: string
}

interface PurchaseOrderFormModalProps {
  isOpen: boolean
  onClose: () => void
  onSaved: (po: PurchaseOrder) => void
  editingOrder?: PurchaseOrder | null
  prefill?: { productId?: number; supplierId?: number | null; quantity?: string } | null
  suppliers: Supplier[]
  products: Product[]
  workspace: WorkspaceId
}

export function PurchaseOrderFormModal({
  isOpen,
  onClose,
  onSaved,
  editingOrder,
  prefill,
  suppliers,
  products,
  workspace,
}: PurchaseOrderFormModalProps) {
  const [supplierId, setSupplierId] = useState('')
  const [orderDate, setOrderDate] = useState('')
  const [expectedDeliveryDate, setExpectedDeliveryDate] = useState('')
  const [lines, setLines] = useState<FormLineItem[]>([
    { product_id: '', uom_code: 'unit', ordered_quantity: '1', unit_cost: '' },
  ])
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!isOpen) return
    setError(null)
    if (editingOrder) {
      setSupplierId(String(editingOrder.supplier_id))
      setOrderDate(editingOrder.order_date || '')
      setExpectedDeliveryDate(editingOrder.expected_delivery_date || '')
      setLines(
        editingOrder.items.map((item) => ({
          product_id: String(item.product_id),
          uom_code: item.uom_code,
          ordered_quantity: item.ordered_quantity,
          unit_cost: item.unit_cost,
        }))
      )
    } else {
      setSupplierId(
        prefill?.supplierId
          ? String(prefill.supplierId)
          : suppliers[0]
            ? String(suppliers[0].id)
            : ''
      )
      setOrderDate('')
      setExpectedDeliveryDate('')
      setLines([
        {
          product_id: prefill?.productId
            ? String(prefill.productId)
            : products[0]
              ? String(products[0].id)
              : '',
          uom_code: 'unit',
          ordered_quantity: prefill?.quantity || '1',
          unit_cost: '',
        },
      ])
    }
  }, [isOpen, editingOrder, prefill, suppliers, products])

  function updateLine(idx: number, patch: Partial<FormLineItem>) {
    setLines((prev) => prev.map((line, i) => (i === idx ? { ...line, ...patch } : line)))
  }

  function addLine() {
    setLines((prev) => [
      ...prev,
      {
        product_id: products[0] ? String(products[0].id) : '',
        uom_code: 'unit',
        ordered_quantity: '1',
        unit_cost: '',
      },
    ])
  }

  function removeLine(idx: number) {
    setLines((prev) => (prev.length > 1 ? prev.filter((_, i) => i !== idx) : prev))
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)

    const parsedSupplierId = Number(supplierId)
    if (!Number.isInteger(parsedSupplierId) || parsedSupplierId <= 0) {
      setError('Please select a valid supplier.')
      return
    }

    const mappedItems: PurchaseOrderItemInput[] = []
    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i]
      const pid = Number(line.product_id)
      const qty = Number(line.ordered_quantity)
      if (!Number.isInteger(pid) || pid <= 0) {
        setError(`Line ${i + 1}: please select a valid product.`)
        return
      }
      if (!line.uom_code.trim()) {
        setError(`Line ${i + 1}: UoM code is required.`)
        return
      }
      if (!Number.isFinite(qty) || qty <= 0) {
        setError(`Line ${i + 1}: ordered quantity must be positive.`)
        return
      }
      const trimmedCost = line.unit_cost.trim()
      if (trimmedCost !== '') {
        const costNum = Number(trimmedCost)
        if (!Number.isFinite(costNum) || costNum < 0) {
          setError(`Line ${i + 1}: unit cost cannot be negative.`)
          return
        }
      }
      mappedItems.push({
        product_id: pid,
        uom_code: line.uom_code.trim(),
        ordered_quantity: line.ordered_quantity.trim(),
        unit_cost: trimmedCost === '' ? null : trimmedCost,
      })
    }

    setSubmitting(true)
    try {
      const saved = editingOrder
        ? await updatePurchaseOrder(
            editingOrder.id,
            {
              supplier_id: parsedSupplierId,
              order_date: orderDate || null,
              expected_delivery_date: expectedDeliveryDate || null,
              items: mappedItems,
            },
            workspace
          )
        : await createPurchaseOrder(
            {
              supplier_id: parsedSupplierId,
              order_date: orderDate || null,
              expected_delivery_date: expectedDeliveryDate || null,
              items: mappedItems,
            },
            workspace
          )
      onSaved(saved)
      onClose()
    } catch (err) {
      setError(formatM11ApiError(err).message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title={editingOrder ? `Edit Purchase Order ${editingOrder.po_number}` : 'New Draft Purchase Order'}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {editingOrder?.order_status === 'approved' && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
            Warning: Editing supplier, quantities, or costs on an <strong>approved</strong> PO will
            invalidate its approval and reset the status to <strong>submitted</strong>.
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Select
            label="Supplier"
            aria-label="PO Supplier"
            value={supplierId}
            onChange={(e) => setSupplierId(e.target.value)}
            options={suppliers.map((s) => ({
              value: String(s.id),
              label: `${s.supplier_name} (#${s.id})`,
            }))}
            placeholder="Select supplier..."
          />
          <Input
            label="Order Date (optional)"
            type="date"
            value={orderDate}
            onChange={(e) => setOrderDate(e.target.value)}
          />
          <Input
            label="Expected Delivery (optional)"
            type="date"
            value={expectedDeliveryDate}
            onChange={(e) => setExpectedDeliveryDate(e.target.value)}
          />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-700 dark:text-slate-200">
              Line Items
            </span>
            <Button type="button" variant="secondary" size="sm" onClick={addLine}>
              + Add Line
            </Button>
          </div>

          {lines.map((line, idx) => (
            <div
              key={idx}
              className="grid grid-cols-1 gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-12 dark:border-slate-800"
            >
              <div className="sm:col-span-4">
                <Select
                  label="Product"
                  aria-label={`Line ${idx + 1} Product`}
                  value={line.product_id}
                  onChange={(e) => updateLine(idx, { product_id: e.target.value })}
                  options={products.map((p) => ({
                    value: String(p.id),
                    label: `${p.stock_code} — ${p.description}`,
                  }))}
                  placeholder="Select product..."
                />
              </div>
              <div className="sm:col-span-2">
                <Input
                  label="UoM"
                  aria-label={`Line ${idx + 1} UoM`}
                  value={line.uom_code}
                  onChange={(e) => updateLine(idx, { uom_code: e.target.value })}
                />
              </div>
              <div className="sm:col-span-3">
                <Input
                  label="Ordered Qty"
                  aria-label={`Line ${idx + 1} Ordered Qty`}
                  value={line.ordered_quantity}
                  onChange={(e) => updateLine(idx, { ordered_quantity: e.target.value })}
                />
              </div>
              <div className="sm:col-span-2">
                <Input
                  label="Unit Cost (INR)"
                  aria-label={`Line ${idx + 1} Unit Cost`}
                  placeholder="Auto"
                  value={line.unit_cost}
                  onChange={(e) => updateLine(idx, { unit_cost: e.target.value })}
                />
              </div>
              <div className="flex items-end sm:col-span-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={lines.length === 1}
                  onClick={() => removeLine(idx)}
                >
                  Remove
                </Button>
              </div>
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting ? 'Saving...' : editingOrder ? 'Save Changes' : 'Create Draft PO'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
