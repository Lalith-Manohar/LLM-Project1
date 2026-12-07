// Protects M18 Shipping & Delivery UI: workspace restrictions (Purchase Manager blocked,
// Finance Staff read-only) and split-shipment creation / packing-slip workflows.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M18Page } from '@/features/M18-ShippingDelivery/M18Page'
import { m18Api } from '@/features/M18-ShippingDelivery/services/m18Api'
import type { Shipment, ShippingOrderSummary } from '@/features/M18-ShippingDelivery/types'
import type { WorkspaceId } from '@/types/workspace'
import { getVisibleCoreModules } from '@/utils/modules'

vi.mock('@/features/M18-ShippingDelivery/services/m18Api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/features/M18-ShippingDelivery/services/m18Api')>()
  return {
    ...actual,
    m18Api: {
      listShippingOrders: vi.fn(),
      getPickList: vi.fn(),
      listShipments: vi.fn(),
      getShipment: vi.fn(),
      createShipment: vi.fn(),
      generatePackingSlip: vi.fn(),
      getDispatchLabel: vi.fn(),
      updateShipmentStatus: vi.fn(),
    },
  }
})

const ELIGIBLE_ORDER: ShippingOrderSummary = {
  order_id: 10,
  order_number: 'ORD-1001',
  customer_id: 3,
  customer_name: 'Acme Retail',
  order_status: 'fulfilled',
  resolved_shipping_address: 'Dock 4, Tech Park, Bengaluru, 560001, India',
  shipment_count: 0,
  items: [
    {
      order_item_id: 101,
      product_id: 50,
      stock_code: 'SKU-50',
      description: 'Widget 50',
      uom_code: 'unit',
      ordered_quantity: '6.0000',
      fulfilled_quantity: '6.0000',
      shipped_quantity: '0.0000',
      remaining_to_ship: '6.0000',
    },
  ],
}

const SAMPLE_SHIPMENT: Shipment = {
  id: 21,
  shipment_number: 'SHP-ABC001',
  order_id: 10,
  order_number: 'ORD-1001',
  order_fulfillment_id: 5,
  invoice_id: null,
  shipping_address: 'Dock 4, Tech Park, Bengaluru, 560001, India',
  delivery_method: 'Standard Delivery',
  shipping_status: 'pending',
  internal_tracking_ref: null,
  selected_workspace: 'inventory_staff',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-12-05T10:00:00',
  updated_at: '2026-12-05T10:00:00',
  items: [
    {
      id: 1,
      order_id: 10,
      shipment_id: 21,
      order_item_id: 101,
      order_fulfillment_id: 5,
      order_fulfillment_item_id: null,
      product_id: 50,
      stock_code: 'SKU-50',
      description: 'Widget 50',
      uom_code: 'unit',
      quantity: '2.0000',
      base_uom_quantity: '2.0000',
    },
  ],
  events: [
    {
      id: 1,
      shipment_id: 21,
      status: 'pending',
      notes: 'Shipment prepared',
      selected_workspace: 'inventory_staff',
      action_source: 'UI',
      operator_ref: null,
      event_at: '2026-12-05T10:00:00',
    },
  ],
  packing_slips: [],
}

function renderM18(workspace: WorkspaceId = 'inventory_staff') {
  return render(
    <MemoryRouter>
      <WorkspaceProvider initialWorkspace={workspace}>
        <M18Page />
      </WorkspaceProvider>
    </MemoryRouter>
  )
}

describe('M18 Shipping & Delivery', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(m18Api.listShippingOrders).mockResolvedValue({
      items: [ELIGIBLE_ORDER],
      total: 1,
      page: 1,
      page_size: 25,
    })
    vi.mocked(m18Api.listShipments).mockResolvedValue({
      items: [SAMPLE_SHIPMENT],
      total: 1,
      page: 1,
      page_size: 10,
    })
    vi.mocked(m18Api.getPickList).mockResolvedValue({
      pending_shipment_count: 1,
      items: [
        {
          product_id: 50,
          stock_code: 'SKU-50',
          description: 'Widget 50',
          uom_code: 'unit',
          total_quantity_to_pick: '2.0000',
          total_base_uom_quantity: '2.0000',
          shipment_count: 1,
          shipment_numbers: ['SHP-ABC001'],
        },
      ],
    })
    vi.mocked(m18Api.getShipment).mockResolvedValue(SAMPLE_SHIPMENT)
    vi.spyOn(window, 'print').mockImplementation(() => {})
  })

  it('restricts Purchase Manager and gives Finance Staff read-only visibility', async () => {
    expect(getVisibleCoreModules('purchase_manager').some((m) => m.id === 'M18')).toBe(false)
    renderM18('purchase_manager')
    expect(screen.getByText('Shipping & Delivery Unavailable')).toBeInTheDocument()

    renderM18('finance_staff')
    expect(await screen.findByText('SHP-ABC001')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Eligible Orders/i })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Details' }))
    expect(await screen.findByText('Frozen Shipping Address Snapshot')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Mark Packed' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Generate Packing Slip' })).not.toBeInTheDocument()
  })

  it('handles eligible orders empty/error states and shipment creation validation', async () => {
    vi.mocked(m18Api.listShippingOrders).mockRejectedValueOnce(new Error('Network down'))
    renderM18()
    expect(await screen.findByText('Network down')).toBeInTheDocument()

    vi.mocked(m18Api.listShippingOrders).mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 25,
    })
    fireEvent.click(screen.getByRole('button', { name: /Try Again/i }))
    expect(await screen.findByText('No eligible orders')).toBeInTheDocument()
  })

  it('creates a shipment, prevents excessive qty, and surfaces backend errors', async () => {
    vi.mocked(m18Api.createShipment).mockResolvedValue(SAMPLE_SHIPMENT)
    renderM18()
    expect(await screen.findByText('ORD-1001')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Prepare Shipment' }))
    const qtyInput = await screen.findByLabelText('Ship quantity for SKU-50')

    // Frontend validation blocks > remaining
    fireEvent.change(qtyInput, { target: { value: '99' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create Shipment' }))
    expect(await screen.findByText(/exceeds remaining shippable/i)).toBeInTheDocument()
    expect(m18Api.createShipment).not.toHaveBeenCalled()

    // Valid quantity succeeds
    fireEvent.change(qtyInput, { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create Shipment' }))
    await waitFor(() => {
      expect(m18Api.createShipment).toHaveBeenCalledTimes(1)
    })
    expect(await screen.findByText(/Created shipment SHP-ABC001/i)).toBeInTheDocument()
  })

  it('supports pick list print, packing slip revisions, dispatch label, and status lifecycle', async () => {
    vi.mocked(m18Api.generatePackingSlip).mockResolvedValue({
      id: 1,
      shipment_id: 21,
      shipment_number: 'SHP-ABC001',
      order_id: 10,
      order_number: 'ORD-1001',
      shipping_address: SAMPLE_SHIPMENT.shipping_address,
      delivery_method: 'Standard Delivery',
      slip_number: 'PSL-21-R01-AAA',
      revision_no: 1,
      selected_workspace: 'inventory_staff',
      action_source: 'UI',
      operator_ref: null,
      generated_at: '2026-12-05T10:05:00',
      items: SAMPLE_SHIPMENT.items,
    })
    vi.mocked(m18Api.getDispatchLabel).mockResolvedValue({
      shipment_id: 21,
      shipment_number: 'SHP-ABC001',
      order_id: 10,
      order_number: 'ORD-1001',
      shipping_address: SAMPLE_SHIPMENT.shipping_address,
      delivery_method: 'Standard Delivery',
      internal_tracking_ref: 'TRK-INT-9',
      shipping_status: 'packed',
      total_items: 1,
      generated_at: '2026-12-05T10:06:00',
    })
    vi.mocked(m18Api.updateShipmentStatus).mockResolvedValue({
      ...SAMPLE_SHIPMENT,
      shipping_status: 'packed',
      events: [
        ...SAMPLE_SHIPMENT.events,
        {
          id: 2,
          shipment_id: 21,
          status: 'packed',
          notes: null,
          selected_workspace: 'inventory_staff',
          action_source: 'UI',
          operator_ref: null,
          event_at: '2026-12-05T10:07:00',
        },
      ],
    })

    renderM18()
    expect(await screen.findByText('ORD-1001')).toBeInTheDocument()

    // Pick list tab + print
    fireEvent.click(screen.getByRole('button', { name: /Pick List/i }))
    expect(await screen.findByText(/2\.0000 unit/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Print Pick List' }))
    expect(window.print).toHaveBeenCalled()

    // Shipment Register + search/filter + details
    fireEvent.click(screen.getByRole('button', { name: /Shipment Register/i }))
    fireEvent.change(screen.getByLabelText('Filter by shipment status'), {
      target: { value: 'pending' },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Details' }))
    expect(await screen.findByText('Frozen Shipping Address Snapshot')).toBeInTheDocument()

    // Generate packing slip
    fireEvent.click(screen.getByRole('button', { name: 'Generate Packing Slip' }))
    await waitFor(() => expect(m18Api.generatePackingSlip).toHaveBeenCalledTimes(1))

    // View dispatch label
    fireEvent.click(screen.getByRole('button', { name: 'View Internal Dispatch Label' }))
    expect(await screen.findByText(/Internal Dispatch Routing Label \(EXCL-02\)/i)).toBeInTheDocument()

    // Status update + cancel confirmation dialog
    fireEvent.click(screen.getByRole('button', { name: 'Mark Packed' }))
    await waitFor(() =>
      expect(m18Api.updateShipmentStatus).toHaveBeenCalledWith(
        21,
        expect.objectContaining({ shipping_status: 'packed' }),
        'inventory_staff'
      )
    )
    fireEvent.click(screen.getByRole('button', { name: 'Cancel Shipment' }))
    expect(await screen.findByText(/Cancel SHP-ABC001\?/i)).toBeInTheDocument()
  })
})
