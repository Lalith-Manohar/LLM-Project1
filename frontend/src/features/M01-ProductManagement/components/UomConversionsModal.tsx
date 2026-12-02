import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  Button,
  ErrorState,
  Input,
  LoadingSpinner,
  Modal,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import {
  formatM01ApiError,
  getProduct,
  listUomConversions,
  rolloverUomConversion,
} from '../services/m01Api'
import type { Product, UomConversion } from '../types'

interface UomConversionsModalProps {
  product: Product | null
  workspace: WorkspaceId
  canManage: boolean
  onClose: () => void
}

export function UomConversionsModal({
  product,
  workspace,
  canManage,
  onClose,
}: UomConversionsModalProps) {
  const [detail, setDetail] = useState<Product | null>(product)
  const [conversions, setConversions] = useState<UomConversion[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [uomCode, setUomCode] = useState('')
  const [factor, setFactor] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const loadData = useCallback(async () => {
    if (!product) return
    setLoading(true)
    setError(null)
    try {
      const [freshProduct, uoms] = await Promise.all([
        getProduct(product.id, workspace),
        listUomConversions(product.id, workspace),
      ])
      setDetail(freshProduct)
      setConversions(uoms)
    } catch (err) {
      setError(formatM01ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [product, workspace])

  useEffect(() => {
    if (product) {
      setDetail(product)
      setUomCode('')
      setFactor('')
      setSubmitError(null)
      void loadData()
    }
  }, [product, loadData])

  const handleRollover = async (e: FormEvent) => {
    e.preventDefault()
    if (!product) return
    if (!uomCode.trim()) {
      setSubmitError('UoM code is required.')
      return
    }
    const num = Number(factor)
    if (!Number.isFinite(num) || num <= 0) {
      setSubmitError('Conversion factor must be strictly greater than zero.')
      return
    }

    setSubmitting(true)
    setSubmitError(null)
    try {
      await rolloverUomConversion(
        product.id,
        {
          uom_code: uomCode.trim(),
          conversion_to_base: factor.trim(),
          selected_workspace: workspace,
          action_source: 'UI',
        },
        workspace
      )
      setUomCode('')
      setFactor('')
      await loadData()
    } catch (err) {
      setSubmitError(formatM01ApiError(err).message)
    } finally {
      setSubmitting(false)
    }
  }

  const columns: TableColumn<UomConversion>[] = [
    { key: 'uom_code', header: 'UoM', render: (row) => <span className="font-mono">{row.uom_code}</span> },
    { key: 'factor', header: 'To Base', render: (row) => row.conversion_to_base },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <StatusBadge variant={row.is_active ? 'success' : 'neutral'}>
          {row.is_active ? 'Active' : 'Historical'}
        </StatusBadge>
      ),
    },
    {
      key: 'effective_from',
      header: 'Effective From',
      render: (row) => row.effective_from.slice(0, 10),
    },
  ]

  return (
    <Modal
      open={product !== null}
      onClose={onClose}
      title={detail ? `Product Detail & UoM — ${detail.stock_code}` : 'Product Detail'}
      description={detail?.description}
      footer={
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-4">
        {detail && (
          <div className="grid grid-cols-2 gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-900/60">
            <div>
              <span className="text-slate-500">Base UoM:</span>{' '}
              <strong className="text-slate-900 dark:text-slate-100">{detail.base_uom}</strong>
            </div>
            <div>
              <span className="text-slate-500">Price:</span>{' '}
              <strong className="text-slate-900 dark:text-slate-100">
                {detail.currency_code} {detail.current_unit_price}
              </strong>
            </div>
            <div>
              <span className="text-slate-500">Lifecycle:</span>{' '}
              <strong className="text-slate-900 dark:text-slate-100">{detail.lifecycle_stage}</strong>
            </div>
            <div>
              <span className="text-slate-500">Fractional Qty:</span>{' '}
              <strong className="text-slate-900 dark:text-slate-100">
                {detail.allow_fractional_qty ? 'Allowed' : 'Integer Only'}
              </strong>
            </div>
          </div>
        )}

        {loading ? (
          <LoadingSpinner label="Loading UoM conversions..." />
        ) : error ? (
          <ErrorState message={error} onRetry={loadData} />
        ) : (
          <Table
            columns={columns}
            data={conversions}
            getRowKey={(row) => row.id}
            emptyTitle="No UoM conversions"
            emptyDescription="No alternate UoM conversions registered for this SKU yet."
          />
        )}

        {canManage && product && (
          <form
            onSubmit={handleRollover}
            className="space-y-3 border-t border-slate-200 pt-3 dark:border-slate-800"
          >
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400">
              Immediate UoM Rollover
            </h4>
            {submitError && (
              <div
                role="alert"
                className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
              >
                {submitError}
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                label="UoM Code"
                placeholder="e.g. box"
                value={uomCode}
                onChange={(e) => setUomCode(e.target.value)}
                disabled={submitting}
              />
              <Input
                label="Conversion To Base"
                placeholder="e.g. 12.000000"
                value={factor}
                onChange={(e) => setFactor(e.target.value)}
                disabled={submitting}
              />
            </div>
            <Button type="submit" size="sm" loading={submitting}>
              Save UoM Conversion
            </Button>
          </form>
        )}
      </div>
    </Modal>
  )
}
