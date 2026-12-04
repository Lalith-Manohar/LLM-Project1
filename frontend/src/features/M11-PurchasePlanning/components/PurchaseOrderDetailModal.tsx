import { useEffect, useState } from 'react'
import { Button, Input, Modal, StatusBadge } from '@/components/shared'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import type { WorkspaceId } from '@/types/workspace'
import {
  approvePurchaseOrder,
  cancelPurchaseOrder,
  formatM11ApiError,
  receivePurchaseOrder,
  rejectPurchaseOrder,
  submitPurchaseOrder,
} from '../services/m11Api'
import type { POStatus, PurchaseOrder, PurchaseOrderReceiveResponse } from '../types'

interface PurchaseOrderDetailModalProps {
  po: PurchaseOrder | null
  isOpen: boolean
  onClose: () => void
  onUpdated: (po: PurchaseOrder) => void
  onEdit: (po: PurchaseOrder) => void
  workspace: WorkspaceId
  supplierNameMap: Map<number, string>
  productNameMap: Map<number, string>
}

export const PO_STATUS_BADGE: Record<
  POStatus,
  { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' | 'info' }
> = {
  draft: { label: 'Draft', variant: 'neutral' },
  submitted: { label: 'Submitted', variant: 'info' },
  approved: { label: 'Approved', variant: 'success' },
  rejected: { label: 'Rejected', variant: 'danger' },
  partially_received: { label: 'Partially Received', variant: 'warning' },
  received: { label: 'Received', variant: 'success' },
  cancelled: { label: 'Cancelled', variant: 'neutral' },
}

function makeIdempotencyKey(poId: number): string {
  const rand =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  return `po-recv-${poId}-${rand}`
}

export function PurchaseOrderDetailModal({
  po,
  isOpen,
  onClose,
  onUpdated,
  onEdit,
  workspace,
  supplierNameMap,
  productNameMap,
}: PurchaseOrderDetailModalProps) {
  const [actionNotes, setActionNotes] = useState('')
  const [actionLoading, setActionLoading] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const [receiveQtys, setReceiveQtys] = useState<Record<number, string>>({})
  const [receiveNotes, setReceiveNotes] = useState('')
  const [receiveIdemKey, setReceiveIdemKey] = useState<string | null>(null)
  const [receiving, setReceiving] = useState(false)
  const [receiveError, setReceiveError] = useState<string | null>(null)
  const [receiveConfirmation, setReceiveConfirmation] =
    useState<PurchaseOrderReceiveResponse | null>(null)

  useEffect(() => {
    if (!isOpen || !po) return
    setActionNotes('')
    setActionError(null)
    setReceiveError(null)
    setReceiveConfirmation(null)
    setReceiveNotes('')
    setReceiveIdemKey(null)
    const initial: Record<number, string> = {}
    for (const item of po.items) {
      initial[item.id] = ''
    }
    setReceiveQtys(initial)
  }, [isOpen, po?.id])

  if (!po) return null

  const isPmOrSm = workspace === 'purchase_manager' || workspace === 'store_manager'
  const canReceiveWorkspace =
    workspace === 'inventory_staff' ||
    workspace === 'purchase_manager' ||
    workspace === 'store_manager'

  const canEdit = isPmOrSm && ['draft', 'submitted', 'approved'].includes(po.order_status)
  const canSubmit = isPmOrSm && po.order_status === 'draft'
  const canCancel = isPmOrSm && ['draft', 'submitted', 'approved'].includes(po.order_status)
  const isEscalated = po.escalation_required || po.split_review_flagged
  const canApproveWorkspace =
    po.order_status === 'submitted' &&
    (workspace === 'store_manager' || (workspace === 'purchase_manager' && !isEscalated))
  const showApproveAction = isPmOrSm && po.order_status === 'submitted'
  const canReject = isPmOrSm && po.order_status === 'submitted'
  const canReceiveStatus =
    po.order_status === 'approved' || po.order_status === 'partially_received'

  async function runLifecycleAction(
    fn: () => Promise<PurchaseOrder>
  ) {
    setActionError(null)
    setActionLoading(true)
    try {
      const updated = await fn()
      onUpdated(updated)
      setActionNotes('')
    } catch (err) {
      setActionError(formatM11ApiError(err).message)
    } finally {
      setActionLoading(false)
    }
  }

  function handleQtyChange(itemId: number, val: string) {
    setReceiveQtys((prev) => ({ ...prev, [itemId]: val }))
    // Reset idempotency key when user alters the receiving payload
    setReceiveIdemKey(null)
    setReceiveError(null)
  }

  async function handleReceiveSubmit() {
    if (!po) return
    setReceiveError(null)
    setReceiveConfirmation(null)

    const itemsPayload: Array<{ purchase_order_item_id: number; quantity_received: string }> = []
    for (const item of po.items) {
      const raw = (receiveQtys[item.id] || '').trim()
      if (!raw) continue
      const qtyNum = Number(raw)
      const outstanding = Number(item.ordered_quantity) - Number(item.received_quantity)
      if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
        setReceiveError(
          `Item #${item.id}: received quantity must be positive.`
        )
        return
      }
      if (qtyNum > outstanding) {
        setReceiveError(
          `Item #${item.id}: quantity ${raw} exceeds outstanding ${outstanding.toFixed(4)}.`
        )
        return
      }
      itemsPayload.push({ purchase_order_item_id: item.id, quantity_received: raw })
    }

    if (itemsPayload.length === 0) {
      setReceiveError('Enter a positive received quantity for at least one item.')
      return
    }

    // Reuse existing key on retries of the same payload, or generate once for this attempt
    const activeKey = receiveIdemKey ?? makeIdempotencyKey(po.id)
    if (!receiveIdemKey) {
      setReceiveIdemKey(activeKey)
    }

    setReceiving(true)
    try {
      const res = await receivePurchaseOrder(
        po.id,
        {
          items: itemsPayload,
          notes: receiveNotes.trim() || null,
          idempotency_key: activeKey,
        },
        workspace
      )
      setReceiveConfirmation(res)
      onUpdated(res.purchase_order)
      // Clear inputs and key after confirmed success
      const cleared: Record<number, string> = {}
      for (const item of res.purchase_order.items) {
        cleared[item.id] = ''
      }
      setReceiveQtys(cleared)
      setReceiveNotes('')
      setReceiveIdemKey(null)
    } catch (err) {
      const formatted = formatM11ApiError(err)
      setReceiveError(
        formatted.status ? `HTTP ${formatted.status}: ${formatted.message}` : formatted.message
      )
    } finally {
      setReceiving(false)
    }
  }

  const badge = PO_STATUS_BADGE[po.order_status] ?? { label: po.order_status, variant: 'neutral' as const }

  return (
    <Modal open={isOpen} onClose={onClose} title={`Purchase Order ${po.po_number}`}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3 dark:border-slate-800">
          <div className="space-y-1 text-sm">
            <div>
              Supplier:{' '}
              <strong>{supplierNameMap.get(po.supplier_id) ?? `Supplier #${po.supplier_id}`}</strong>{' '}
              | Order Date: <span className="font-mono">{po.order_date}</span>
              {po.expected_delivery_date && (
                <>
                  {' '}
                  | Expected: <span className="font-mono">{po.expected_delivery_date}</span>
                </>
              )}
            </div>
            <div className="text-xs text-slate-500">
              Total:{' '}
              <strong className="font-mono text-slate-800 dark:text-slate-100">
                {po.currency_code} {po.total_cost}
              </strong>{' '}
              | Tier: <strong>{po.approval_tier ?? 'Pending'}</strong>
              {po.escalation_required && (
                <span className="ml-2 text-amber-600 dark:text-amber-400">
                  Escalated{po.escalation_reason ? `: ${po.escalation_reason}` : ''}
                </span>
              )}
              {po.split_review_flagged && (
                <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200">
                  Split-Review Flagged
                </span>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <RelatedModulesMenu entityType="purchase_order" entityId={po.id} />
            <StatusBadge variant={badge.variant}>{badge.label}</StatusBadge>
          </div>
        </div>

        {actionError && (
          <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
            {actionError}
          </div>
        )}

        <div>
          <h4 className="mb-2 text-sm font-semibold text-slate-800 dark:text-slate-200">
            Line Items
          </h4>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
            <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
              <thead className="bg-slate-50 dark:bg-slate-900">
                <tr>
                  <th className="px-3 py-2 text-left">Product</th>
                  <th className="px-3 py-2 text-left">UoM</th>
                  <th className="px-3 py-2 text-right">Ordered</th>
                  <th className="px-3 py-2 text-right">Received</th>
                  <th className="px-3 py-2 text-right">Outstanding</th>
                  <th className="px-3 py-2 text-right">Unit Cost</th>
                  <th className="px-3 py-2 text-right">Line Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {po.items.map((item) => {
                  const outstanding = (
                    Number(item.ordered_quantity) - Number(item.received_quantity)
                  ).toFixed(4)
                  return (
                    <tr key={item.id}>
                      <td className="px-3 py-2">
                        {productNameMap.get(item.product_id) ?? `Product #${item.product_id}`}
                      </td>
                      <td className="px-3 py-2 font-mono">
                        {item.uom_code} (×{item.base_uom_conversion_factor})
                      </td>
                      <td className="px-3 py-2 text-right font-mono">{item.ordered_quantity}</td>
                      <td className="px-3 py-2 text-right font-mono">{item.received_quantity}</td>
                      <td className="px-3 py-2 text-right font-mono font-semibold">{outstanding}</td>
                      <td className="px-3 py-2 text-right font-mono">{item.unit_cost}</td>
                      <td className="px-3 py-2 text-right font-mono">{item.line_total}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

        {(canEdit || canSubmit || showApproveAction || canReject || canCancel) && (
          <div className="space-y-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
              Lifecycle & Governance Actions
            </h4>
            <Input
              label="Review / Action Notes (required for Reject)"
              aria-label="Review Notes"
              value={actionNotes}
              onChange={(e) => setActionNotes(e.target.value)}
              placeholder="Optional for submit/approve/cancel; mandatory for reject..."
            />
            {showApproveAction && !canApproveWorkspace && (
              <div className="text-xs text-amber-700 dark:text-amber-300">
                Escalated or split-flagged PO requires <strong>Store Manager (Admin)</strong>{' '}
                approval.
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              {canEdit && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={actionLoading}
                  onClick={() => onEdit(po)}
                >
                  Edit PO
                </Button>
              )}
              {canSubmit && (
                <Button
                  type="button"
                  size="sm"
                  disabled={actionLoading}
                  onClick={() =>
                    void runLifecycleAction(() =>
                      submitPurchaseOrder(po.id, { review_notes: actionNotes || null }, workspace)
                    )
                  }
                >
                  Submit for Approval
                </Button>
              )}
              {showApproveAction && (
                <Button
                  type="button"
                  size="sm"
                  disabled={actionLoading || !canApproveWorkspace}
                  onClick={() =>
                    void runLifecycleAction(() =>
                      approvePurchaseOrder(po.id, { review_notes: actionNotes || null }, workspace)
                    )
                  }
                >
                  Approve PO
                </Button>
              )}
              {canReject && (
                <Button
                  type="button"
                  variant="danger"
                  size="sm"
                  disabled={actionLoading}
                  onClick={() => {
                    if (!actionNotes.trim()) {
                      setActionError('Review notes are required when rejecting a Purchase Order.')
                      return
                    }
                    void runLifecycleAction(() =>
                      rejectPurchaseOrder(po.id, { review_notes: actionNotes.trim() }, workspace)
                    )
                  }}
                >
                  Reject PO
                </Button>
              )}
              {canCancel && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={actionLoading}
                  onClick={() =>
                    void runLifecycleAction(() =>
                      cancelPurchaseOrder(po.id, { review_notes: actionNotes || null }, workspace)
                    )
                  }
                >
                  Cancel PO
                </Button>
              )}
            </div>
          </div>
        )}

        {canReceiveStatus && canReceiveWorkspace && (
          <div className="space-y-3 rounded-lg border border-indigo-200 bg-indigo-50/40 p-3 dark:border-indigo-900 dark:bg-indigo-950/20">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                Receive Goods (Atomic Stock & M10 Movement)
              </h4>
              {receiveIdemKey && (
                <span className="font-mono text-[11px] text-slate-500">
                  Retry Key: {receiveIdemKey}
                </span>
              )}
            </div>

            {receiveError && (
              <div className="rounded-lg border border-red-300 bg-red-50 p-2.5 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
                {receiveError}
              </div>
            )}

            {receiveConfirmation && (
              <div className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
                <div>
                  Receipt <strong>{receiveConfirmation.receipt.receipt_number}</strong> recorded (
                  {receiveConfirmation.movement_ids.length} movement(s), PO status:{' '}
                  <strong>{receiveConfirmation.purchase_order.order_status}</strong>).
                </div>
              </div>
            )}

            <div className="space-y-2">
              {po.items.map((item) => {
                const outstanding = Number(item.ordered_quantity) - Number(item.received_quantity)
                return (
                  <div
                    key={item.id}
                    className="grid grid-cols-1 items-center gap-2 sm:grid-cols-12"
                  >
                    <div className="text-xs sm:col-span-5">
                      <div className="font-medium">
                        {productNameMap.get(item.product_id) ?? `Product #${item.product_id}`}
                      </div>
                      <div className="font-mono text-slate-500">
                        Ordered: {item.ordered_quantity} | Received: {item.received_quantity} |
                        Outstanding: {outstanding.toFixed(4)}
                      </div>
                    </div>
                    <div className="sm:col-span-4">
                      <Input
                        label="Receive Qty"
                        aria-label={`Receive Qty Item ${item.id}`}
                        placeholder="0.0000"
                        disabled={outstanding <= 0 || receiving}
                        value={receiveQtys[item.id] ?? ''}
                        onChange={(e) => handleQtyChange(item.id, e.target.value)}
                      />
                    </div>
                  </div>
                )
              })}
            </div>

            <Input
              label="Receipt Notes (optional)"
              aria-label="Receipt Notes"
              value={receiveNotes}
              onChange={(e) => {
                setReceiveNotes(e.target.value)
                setReceiveIdemKey(null)
              }}
            />

            <div className="flex justify-end">
              <Button type="button" disabled={receiving} onClick={() => void handleReceiveSubmit()}>
                {receiving ? 'Recording Receipt...' : 'Record Goods Receipt'}
              </Button>
            </div>
          </div>
        )}

        <div>
          <h4 className="mb-2 text-sm font-semibold text-slate-800 dark:text-slate-200">
            Approval & Governance History
          </h4>
          {po.approvals.length === 0 ? (
            <p className="text-xs text-slate-500">No governance events recorded yet.</p>
          ) : (
            <div className="space-y-1.5">
              {po.approvals.map((app) => (
                <div
                  key={app.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                >
                  <div>
                    <strong className="uppercase">{app.decision_event}</strong>
                    {app.approval_tier && <span className="ml-2 font-mono">({app.approval_tier})</span>}
                    {app.review_notes && <span className="ml-2 text-slate-600 dark:text-slate-300">— {app.review_notes}</span>}
                  </div>
                  <div className="font-mono text-slate-500">
                    {app.selected_workspace ?? 'system'} · {app.event_at}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </Modal>
  )
}
