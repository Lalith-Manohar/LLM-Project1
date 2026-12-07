// M18 Shipping & Delivery: manages eligible fulfilled orders, 1:N split shipments
// (CreateShipmentModal), pick lists, printable packing slips, and ShipmentDetailDrawer.
import { useEffect, useState } from 'react'
import {
  Button,
  Card,
  CardContent,
  EmptyState,
  ErrorState,
  PageHeader,
  StatusBadge,
} from '@/components/shared'
import type { StatusVariant } from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { CreateShipmentModal } from './components/CreateShipmentModal'
import { ShipmentDetailDrawer } from './components/ShipmentDetailDrawer'
import { formatM18ApiError, m18Api } from './services/m18Api'
import type {
  PickListResponse,
  Shipment,
  ShippingOrderSummary,
  ShippingStatus,
} from './types'

type M18Tab = 'orders' | 'shipments' | 'picklist'

const STATUS_VARIANT: Record<ShippingStatus, StatusVariant> = {
  pending: 'warning',
  packed: 'info',
  dispatched: 'default',
  delivered: 'success',
  cancelled: 'danger',
}

export function M18Page() {
  const { activeWorkspace } = useWorkspace()
  const isPurchaseManager = activeWorkspace === 'purchase_manager'
  const isReadOnly = activeWorkspace === 'finance_staff'

  const [tab, setTab] = useState<M18Tab>(isReadOnly ? 'shipments' : 'orders')
  const [orders, setOrders] = useState<ShippingOrderSummary[]>([])
  const [ordersTotal, setOrdersTotal] = useState(0)
  const [shipments, setShipments] = useState<Shipment[]>([])
  const [shipmentsTotal, setShipmentsTotal] = useState(0)
  const [pickList, setPickList] = useState<PickListResponse | null>(null)
  const [selectedShipment, setSelectedShipment] = useState<Shipment | null>(null)
  const [createOrder, setCreateOrder] = useState<ShippingOrderSummary | null>(null)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<ShippingStatus | ''>('')
  const [page, setPage] = useState(1)
  const pageSize = 10

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const loadAll = async (targetPage = page) => {
    setLoading(true)
    setError(null)
    try {
      const [ordRes, shipRes, pickRes] = await Promise.all([
        m18Api.listShippingOrders({ page: 1, page_size: 25 }, activeWorkspace),
        m18Api.listShipments(
          {
            search: search.trim() || undefined,
            shipping_status: statusFilter || undefined,
            page: targetPage,
            page_size: pageSize,
          },
          activeWorkspace
        ),
        m18Api.getPickList(undefined, activeWorkspace),
      ])
      setOrders(ordRes.items)
      setOrdersTotal(ordRes.total)
      setShipments(shipRes.items)
      setShipmentsTotal(shipRes.total)
      setPickList(pickRes)
    } catch (err) {
      setError(formatM18ApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!isPurchaseManager) {
      void loadAll(page)
    }
  }, [activeWorkspace, statusFilter, page])

  if (isPurchaseManager) {
    return (
      <EmptyState
        title="Shipping & Delivery Unavailable"
        description="M18 Shipping & Delivery is not part of the Purchase Manager workspace."
      />
    )
  }

  const openShipmentDetail = async (shipmentId: number) => {
    setError(null)
    try {
      const detail = await m18Api.getShipment(shipmentId, activeWorkspace)
      setSelectedShipment(detail)
    } catch (err) {
      setError(formatM18ApiError(err))
    }
  }

  const countByStatus = (st: ShippingStatus) =>
    shipments.filter((s) => s.shipping_status === st).length

  const totalPages = Math.max(1, Math.ceil(shipmentsTotal / pageSize))

  return (
    <div className="space-y-6">
      <PageHeader
        title="M18 — Shipping & Delivery"
        description={
          isReadOnly
            ? 'Read-only delivery status, packing slip, and shipment timeline visibility.'
            : 'Internal warehouse pick lists, 1:N split shipments, packing slips, and routing labels.'
        }
      />

      {notice && (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </div>
      )}
      {error && <ErrorState message={error} onRetry={() => void loadAll(page)} />}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-6 print:hidden">
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Eligible Orders</div><div className="text-lg font-semibold">{ordersTotal}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Pending (Page)</div><div className="text-lg font-semibold">{countByStatus('pending')}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Packed (Page)</div><div className="text-lg font-semibold">{countByStatus('packed')}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Dispatched (Page)</div><div className="text-lg font-semibold">{countByStatus('dispatched')}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Delivered (Page)</div><div className="text-lg font-semibold">{countByStatus('delivered')}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Cancelled (Page)</div><div className="text-lg font-semibold">{countByStatus('cancelled')}</div></CardContent></Card>
      </div>

      <div className="flex flex-wrap gap-2 border-b pb-2 print:hidden">
        {!isReadOnly && (
          <Button variant={tab === 'orders' ? 'primary' : 'outline'} size="sm" onClick={() => setTab('orders')}>
            Eligible Orders ({ordersTotal})
          </Button>
        )}
        <Button variant={tab === 'shipments' ? 'primary' : 'outline'} size="sm" onClick={() => setTab('shipments')}>
          Shipment Register ({shipmentsTotal})
        </Button>
        {!isReadOnly && (
          <Button variant={tab === 'picklist' ? 'primary' : 'outline'} size="sm" onClick={() => setTab('picklist')}>
            Pick List ({pickList?.pending_shipment_count ?? 0})
          </Button>
        )}
      </div>

      {tab === 'orders' && !isReadOnly && (
        <div className="rounded-lg border bg-white p-4">
          {loading ? (
            <p className="text-sm text-slate-500">Loading eligible orders...</p>
          ) : orders.length === 0 ? (
            <EmptyState title="No eligible orders" description="Fulfill a confirmed order in M05 to prepare shipments." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-slate-500">
                  <tr>
                    <th className="py-2">Order</th>
                    <th className="py-2">Customer</th>
                    <th className="py-2">Status</th>
                    <th className="py-2">Destination</th>
                    <th className="py-2">Remaining Items</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {orders.map((ord) => {
                    const hasRemaining = ord.items.some((i) => Number(i.remaining_to_ship) > 0)
                    return (
                      <tr key={ord.order_id}>
                        <td className="py-2 font-medium">{ord.order_number}</td>
                        <td className="py-2">{ord.customer_name}</td>
                        <td className="py-2">{ord.order_status}</td>
                        <td className="py-2">{ord.resolved_shipping_address || 'UNAVAILABLE'}</td>
                        <td className="py-2">
                          {ord.items.map((i) => `${i.stock_code}: ${i.remaining_to_ship}`).join(', ')}
                        </td>
                        <td className="py-2 text-right">
                          <Button
                            size="sm"
                            disabled={!hasRemaining || !ord.resolved_shipping_address}
                            onClick={() => setCreateOrder(ord)}
                          >
                            Prepare Shipment
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'shipments' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <input
              type="text"
              placeholder="Search shipment # or tracking..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="rounded border px-3 py-1.5 text-sm"
            />
            <select
              aria-label="Filter by shipment status"
              value={statusFilter}
              onChange={(e) => {
                setPage(1)
                setStatusFilter(e.target.value as ShippingStatus | '')
              }}
              className="rounded border px-2 py-1.5 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="packed">Packed</option>
              <option value="dispatched">Dispatched</option>
              <option value="delivered">Delivered</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <Button size="sm" onClick={() => void loadAll(1)}>
              Search
            </Button>
          </div>

          <div className="rounded-lg border bg-white p-4">
            {loading ? (
              <p className="text-sm text-slate-500">Loading shipments...</p>
            ) : shipments.length === 0 ? (
              <EmptyState title="No shipments found" description="Create a shipment from Eligible Orders." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b text-slate-500">
                    <tr>
                      <th className="py-2">Shipment #</th>
                      <th className="py-2">Order</th>
                      <th className="py-2">Status</th>
                      <th className="py-2">Destination</th>
                      <th className="py-2">Tracking Ref</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {shipments.map((sh) => (
                      <tr key={sh.id}>
                        <td className="py-2 font-medium">{sh.shipment_number}</td>
                        <td className="py-2">{sh.order_number ?? `#${sh.order_id}`}</td>
                        <td className="py-2">
                          <StatusBadge variant={STATUS_VARIANT[sh.shipping_status]}>
                            {sh.shipping_status}
                          </StatusBadge>
                        </td>
                        <td className="py-2 max-w-xs truncate">{sh.shipping_address}</td>
                        <td className="py-2">{sh.internal_tracking_ref || '—'}</td>
                        <td className="py-2 text-right">
                          <Button size="sm" variant="outline" onClick={() => void openShipmentDetail(sh.id)}>
                            Details
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="mt-3 flex items-center justify-between text-xs text-slate-600 print:hidden">
              <span>Page {page} of {totalPages} ({shipmentsTotal} total)</span>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  Previous
                </Button>
                <Button size="sm" variant="outline" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                  Next
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'picklist' && !isReadOnly && (
        <div className="rounded-lg border bg-white p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">
              Warehouse Pick List ({pickList?.pending_shipment_count ?? 0} pending shipments)
            </h3>
            <Button size="sm" variant="outline" onClick={() => window.print()} className="print:hidden">
              Print Pick List
            </Button>
          </div>
          {!pickList || pickList.items.length === 0 ? (
            <EmptyState title="Nothing to pick" description="No pending shipments require picking." />
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b text-slate-500">
                <tr>
                  <th className="py-2">SKU</th>
                  <th className="py-2">Description</th>
                  <th className="py-2">Qty to Pick</th>
                  <th className="py-2">Pending Shipments</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {pickList.items.map((item) => (
                  <tr key={`${item.product_id}-${item.uom_code}`}>
                    <td className="py-2 font-medium">{item.stock_code}</td>
                    <td className="py-2">{item.description}</td>
                    <td className="py-2 font-semibold">{item.total_quantity_to_pick} {item.uom_code}</td>
                    <td className="py-2">{item.shipment_numbers.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {selectedShipment && (
        <ShipmentDetailDrawer
          shipment={selectedShipment}
          workspace={activeWorkspace}
          readOnly={isReadOnly}
          onUpdated={(updated) => {
            setSelectedShipment(updated)
            void loadAll(page)
          }}
          onClose={() => setSelectedShipment(null)}
        />
      )}

      <CreateShipmentModal
        open={createOrder !== null}
        order={createOrder}
        workspace={activeWorkspace}
        onClose={() => setCreateOrder(null)}
        onCreated={(created) => {
          setCreateOrder(null)
          setNotice(`Created shipment ${created.shipment_number}.`)
          setSelectedShipment(created)
          setTab('shipments')
          void loadAll(1)
        }}
      />
    </div>
  )
}
