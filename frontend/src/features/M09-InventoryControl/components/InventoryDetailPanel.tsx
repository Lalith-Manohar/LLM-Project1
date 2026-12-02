import { FormEvent, useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Select,
  StatusBadge,
} from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import {
  createInventoryAdjustment,
  formatM09ApiError,
  updateInventorySettings,
} from '../services/m09Api'
import type { InventoryStockItem, MovementType, StockStatus } from '../types'

interface InventoryDetailPanelProps {
  item: InventoryStockItem
  workspace: WorkspaceId
  onBack: () => void
  onUpdated: (updated: InventoryStockItem) => void
}

const STATUS_BADGE_MAP: Record<StockStatus, { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' }> = {
  in_stock: { label: 'In Stock', variant: 'success' },
  low_stock: { label: 'Low Stock', variant: 'warning' },
  out_of_stock: { label: 'Out of Stock', variant: 'danger' },
  inactive: { label: 'Inactive SKU', variant: 'neutral' },
}

export function InventoryDetailPanel({
  item,
  workspace,
  onBack,
  onUpdated,
}: InventoryDetailPanelProps) {
  const [movementType, setMovementType] = useState<MovementType>('adjustment')
  const [quantityDelta, setQuantityDelta] = useState('')
  const [reason, setReason] = useState('')
  const [operatorRef, setOperatorRef] = useState('')
  const [adjSubmitting, setAdjSubmitting] = useState(false)
  const [adjError, setAdjError] = useState<string | null>(null)
  const [adjSuccess, setAdjSuccess] = useState<string | null>(null)

  const [minStockInput, setMinStockInput] = useState(item.minimum_stock)
  const [safetyFactorInput, setSafetyFactorInput] = useState(item.safety_factor)
  const [setSubmitting, setSetSubmitting] = useState(false)
  const [setError, setSetError] = useState<string | null>(null)
  const [setSuccess, setSetSuccess] = useState<string | null>(null)

  useEffect(() => {
    setMinStockInput(item.minimum_stock)
    setSafetyFactorInput(item.safety_factor)
  }, [item.product_id, item.minimum_stock, item.safety_factor])

  const badge = STATUS_BADGE_MAP[item.stock_status]

  async function handleAdjustmentSubmit(e: FormEvent) {
    e.preventDefault()
    if (adjSubmitting) return
    setAdjError(null)
    setAdjSuccess(null)

    const trimmedQty = quantityDelta.trim()
    const numQty = Number(trimmedQty)
    if (!trimmedQty || Number.isNaN(numQty) || numQty === 0) {
      setAdjError('Quantity delta must be a non-zero number.')
      return
    }
    if (movementType === 'damaged' && numQty > 0) {
      setAdjError('Damaged movement requires a negative quantity delta.')
      return
    }
    const trimmedReason = reason.trim()
    if (!trimmedReason) {
      setAdjError('Adjustment reason is required.')
      return
    }

    setAdjSubmitting(true)
    try {
      const res = await createInventoryAdjustment(
        {
          product_id: item.product_id,
          quantity_delta: trimmedQty,
          movement_type: movementType,
          reason: trimmedReason,
          selected_workspace: workspace,
          action_source: 'UI',
          operator_ref: operatorRef.trim() || undefined,
        },
        workspace
      )
      setQuantityDelta('')
      setReason('')
      setAdjSuccess(
        `Adjustment applied (movement #${res.movement_id}). Resulting physical stock: ${res.resulting_quantity}.`
      )
      onUpdated(res.inventory)
    } catch (err) {
      setAdjError(formatM09ApiError(err).message)
    } finally {
      setAdjSubmitting(false)
    }
  }

  async function handleSettingsSubmit(e: FormEvent) {
    e.preventDefault()
    if (setSubmitting) return
    setSetError(null)
    setSetSuccess(null)

    const trimmedMin = minStockInput.trim()
    const trimmedSafety = safetyFactorInput.trim()
    const minChanged = trimmedMin !== item.minimum_stock
    const safetyChanged = trimmedSafety !== item.safety_factor

    if (!minChanged && !safetyChanged) {
      setSetError('Change at least one setting (minimum stock or safety factor) before saving.')
      return
    }

    if (minChanged) {
      const numMin = Number(trimmedMin)
      if (!trimmedMin || Number.isNaN(numMin) || numMin < 0) {
        setSetError('Minimum stock must be 0 or greater.')
        return
      }
    }
    if (safetyChanged) {
      const numSafety = Number(trimmedSafety)
      if (!trimmedSafety || Number.isNaN(numSafety) || numSafety < 1) {
        setSetError('Safety factor must be at least 1.00.')
        return
      }
    }

    setSetSubmitting(true)
    try {
      const updated = await updateInventorySettings(
        item.product_id,
        {
          ...(minChanged ? { minimum_stock: trimmedMin } : {}),
          ...(safetyChanged ? { safety_factor: trimmedSafety } : {}),
          selected_workspace: workspace,
          action_source: 'UI',
        },
        workspace
      )
      setSetSuccess('Inventory settings updated.')
      onUpdated(updated)
    } catch (err) {
      setSetError(formatM09ApiError(err).message)
    } finally {
      setSetSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button type="button" variant="outline" size="sm" onClick={onBack}>
          <ArrowLeft className="h-4 w-4" />
          Back to Inventory List
        </Button>
        <StatusBadge variant={badge.variant}>{badge.label}</StatusBadge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>
            {item.stock_code} — {item.description}
          </CardTitle>
          <CardDescription>
            Category: {item.category_name ?? 'Uncategorized'} | Base UoM: {item.base_uom} |{' '}
            {item.is_active ? 'Active SKU' : 'Inactive SKU'}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="text-xs font-medium text-slate-500">Physical Stock</div>
              <div className="mt-1 text-xl font-semibold">{item.physical_stock}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="text-xs font-medium text-slate-500">Reserved Stock</div>
              <div className="mt-1 text-xl font-semibold">{item.reserved_stock}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="text-xs font-medium text-slate-500">Available Stock</div>
              <div className="mt-1 text-xl font-semibold">{item.available_stock}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="text-xs font-medium text-slate-500">Incoming Stock</div>
              <div className="mt-1 text-xl font-semibold">{item.incoming_stock}</div>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="text-xs font-medium text-slate-500">Projected Available</div>
              <div className="mt-1 text-xl font-semibold">{item.projected_available_stock}</div>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-6 text-sm text-slate-600 dark:text-slate-300">
            <span>
              <strong>Minimum Stock:</strong> {item.minimum_stock}
            </span>
            <span>
              <strong>Safety Factor:</strong> {item.safety_factor}
            </span>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Stock Adjustment</CardTitle>
            <CardDescription>
              Apply an audited physical stock increase, decrease, or damaged write-off.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAdjustmentSubmit} className="space-y-4">
              <Select
                label="Movement Type"
                value={movementType}
                onChange={(e) => setMovementType(e.target.value as MovementType)}
                options={[
                  { value: 'adjustment', label: 'Manual Adjustment (+/-)' },
                  { value: 'damaged', label: 'Damaged Write-Off (-)' },
                ]}
              />
              <Input
                label="Quantity Delta"
                type="text"
                inputMode="decimal"
                placeholder="e.g. 10 or -5"
                value={quantityDelta}
                onChange={(e) => setQuantityDelta(e.target.value)}
                required
              />
              <Input
                label="Reason"
                type="text"
                placeholder="Cycle count reconciliation or damage note"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                required
              />
              <Input
                label="Operator Reference (Optional)"
                type="text"
                placeholder="e.g. staff-01"
                value={operatorRef}
                onChange={(e) => setOperatorRef(e.target.value)}
              />
              {adjError && (
                <p role="alert" className="text-sm font-medium text-rose-600 dark:text-rose-400">
                  {adjError}
                </p>
              )}
              {adjSuccess && (
                <p role="status" className="text-sm font-medium text-emerald-600 dark:text-emerald-400">
                  {adjSuccess}
                </p>
              )}
              <Button type="submit" disabled={adjSubmitting}>
                {adjSubmitting ? 'Applying Adjustment...' : 'Apply Stock Adjustment'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Inventory Settings</CardTitle>
            <CardDescription>
              Configure per-SKU minimum stock threshold and safety factor (at least 1.00).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSettingsSubmit} className="space-y-4">
              <Input
                label="Minimum Stock"
                type="text"
                inputMode="decimal"
                value={minStockInput}
                onChange={(e) => setMinStockInput(e.target.value)}
              />
              <Input
                label="Safety Factor"
                type="text"
                inputMode="decimal"
                value={safetyFactorInput}
                onChange={(e) => setSafetyFactorInput(e.target.value)}
              />
              {setError && (
                <p role="alert" className="text-sm font-medium text-rose-600 dark:text-rose-400">
                  {setError}
                </p>
              )}
              {setSuccess && (
                <p role="status" className="text-sm font-medium text-emerald-600 dark:text-emerald-400">
                  {setSuccess}
                </p>
              )}
              <Button type="submit" disabled={setSubmitting}>
                {setSubmitting ? 'Saving Settings...' : 'Save Inventory Settings'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
