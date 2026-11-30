import { useEffect, useState, type FormEvent } from 'react'
import { Button, Input, Modal, Select } from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import { createProduct, formatM01ApiError, updateProduct } from '../services/m01Api'
import type { Category, Product } from '../types'

interface ProductFormModalProps {
  open: boolean
  product: Product | null
  categories: Category[]
  workspace: WorkspaceId
  onClose: () => void
  onSaved: () => void
}

export function ProductFormModal({
  open,
  product,
  categories,
  workspace,
  onClose,
  onSaved,
}: ProductFormModalProps) {
  const isEdit = product !== null

  const [stockCode, setStockCode] = useState('')
  const [description, setDescription] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [baseUom, setBaseUom] = useState('unit')
  const [unitPrice, setUnitPrice] = useState('0.00')
  const [allowFractionalQty, setAllowFractionalQty] = useState(false)
  const [isUciBaseline, setIsUciBaseline] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    if (product) {
      setStockCode(product.stock_code)
      setDescription(product.description)
      setCategoryId(product.category_id ? String(product.category_id) : '')
      setBaseUom(product.base_uom)
      setUnitPrice(product.current_unit_price)
      setAllowFractionalQty(product.allow_fractional_qty)
      setIsUciBaseline(product.is_uci_baseline)
    } else {
      setStockCode('')
      setDescription('')
      setCategoryId('')
      setBaseUom('unit')
      setUnitPrice('0.00')
      setAllowFractionalQty(false)
      setIsUciBaseline(false)
    }
  }, [open, product])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!isEdit && !stockCode.trim()) {
      setError('Stock code is required.')
      return
    }
    if (!description.trim()) {
      setError('Description is required.')
      return
    }
    if (!baseUom.trim()) {
      setError('Base UoM is required.')
      return
    }
    const parsedPrice = Number(unitPrice)
    if (!Number.isFinite(parsedPrice) || parsedPrice < 0) {
      setError('Current unit price must be a non-negative number.')
      return
    }

    setSaving(true)
    setError(null)
    try {
      const parsedCategory = categoryId ? Number(categoryId) : null
      if (isEdit && product) {
        await updateProduct(
          product.id,
          {
            description: description.trim(),
            category_id: parsedCategory,
            base_uom: baseUom.trim(),
            allow_fractional_qty: allowFractionalQty,
            current_unit_price: unitPrice.trim(),
            selected_workspace: workspace,
            action_source: 'UI',
          },
          workspace
        )
      } else {
        await createProduct(
          {
            stock_code: stockCode.trim().toUpperCase(),
            description: description.trim(),
            category_id: parsedCategory,
            base_uom: baseUom.trim(),
            allow_fractional_qty: allowFractionalQty,
            current_unit_price: unitPrice.trim(),
            currency_code: 'INR',
            is_uci_baseline: isUciBaseline,
            selected_workspace: workspace,
            action_source: 'UI',
          },
          workspace
        )
      }
      onSaved()
      onClose()
    } catch (err) {
      setError(formatM01ApiError(err).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit Product — ${product?.stock_code}` : 'Create Product'}
      description={
        isEdit
          ? 'Update product catalog details. Stock code is immutable.'
          : 'Add a new SKU to the master catalog (INR default currency).'
      }
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form="m01-product-form" loading={saving}>
            {isEdit ? 'Save Changes' : 'Create Product'}
          </Button>
        </>
      }
    >
      <form id="m01-product-form" onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div
            role="alert"
            className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
          >
            {error}
          </div>
        )}

        <Input
          label="Stock Code *"
          value={stockCode}
          onChange={(e) => setStockCode(e.target.value)}
          placeholder="e.g. SKU-1001"
          disabled={isEdit || saving}
          maxLength={50}
        />

        <Input
          label="Description *"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Product description"
          disabled={saving}
          maxLength={255}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label="Category"
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            placeholder="Uncategorized"
            options={categories.map((cat) => ({ value: String(cat.id), label: cat.name }))}
            disabled={saving}
          />
          <Input
            label="Base UoM *"
            value={baseUom}
            onChange={(e) => setBaseUom(e.target.value)}
            placeholder="unit"
            disabled={saving}
            maxLength={32}
          />
        </div>

        <Input
          label="Current Unit Price (INR) *"
          type="number"
          step="0.01"
          min="0"
          value={unitPrice}
          onChange={(e) => setUnitPrice(e.target.value)}
          disabled={saving}
        />

        <div className="flex flex-wrap gap-4 pt-1">
          <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={allowFractionalQty}
              onChange={(e) => setAllowFractionalQty(e.target.checked)}
              disabled={saving}
            />
            Allow Fractional Quantity
          </label>

          {!isEdit && (
            <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={isUciBaseline}
                onChange={(e) => setIsUciBaseline(e.target.checked)}
                disabled={saving}
              />
              UCI Baseline SKU
            </label>
          )}
        </div>
      </form>
    </Modal>
  )
}
