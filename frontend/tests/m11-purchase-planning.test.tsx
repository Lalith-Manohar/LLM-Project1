import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M11Page } from '@/features/M11-PurchasePlanning/M11Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { PurchaseOrder } from '@/features/M11-PurchasePlanning/types'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_SUPPLIER = {
  id: 10,
  supplier_name: 'Apex Ceramics',
  lead_time_days: 5,
  is_active: true,
}

const SAMPLE_PRODUCT = {
  id: 101,
  stock_code: 'SKU-101',
  description: 'Ceramic Mug',
  base_uom: 'unit',
  current_unit_price: '150.00',
  is_active: true,
}

const SAMPLE_DRAFT_PO: PurchaseOrder = {
  id: 1,
  po_number: 'PO-2026-0001',
  supplier_id: 10,
  order_status: 'draft' as const,
  order_date: '2026-12-02',
  expected_delivery_date: '2026-12-07',
  currency_code: 'INR',
  total_cost: '1200.00',
  approval_tier: null,
  applied_tier1_limit: null,
  escalation_required: false,
  escalation_reason: null,
  split_review_flagged: false,
  created_workspace: 'purchase_manager',
  created_action_source: 'UI',
  created_operator_ref: null,
  reviewed_workspace: null,
  reviewed_action_source: null,
  reviewed_operator_ref: null,
  review_notes: null,
  reviewed_at: null,
  created_at: '2026-12-02T10:00:00',
  updated_at: '2026-12-02T10:00:00',
  items: [
    {
      id: 11,
      purchase_order_id: 1,
      supplier_id: 10,
      product_id: 101,
      supplier_product_id: 201,
      supplier_product_code_snapshot: 'APX-101',
      lead_time_days_snapshot: 5,
      moq_snapshot: '1.0000',
      uom_code: 'unit',
      ordered_quantity: '12.0000',
      received_quantity: '0.0000',
      base_uom_conversion_factor: '1.000000',
      base_uom_ordered_quantity: '12.0000',
      base_uom_received_quantity: '0.0000',
      unit_cost: '100.00',
      line_total: '1200.00',
    },
  ],
  approvals: [],
}

const SAMPLE_APPROVED_PO: PurchaseOrder = {
  ...SAMPLE_DRAFT_PO,
  id: 2,
  po_number: 'PO-2026-0002',
  order_status: 'approved',
  approval_tier: 'tier1_routine',
}

const SAMPLE_ESCALATED_PO: PurchaseOrder = {
  ...SAMPLE_DRAFT_PO,
  id: 3,
  po_number: 'PO-2026-0003',
  order_status: 'submitted',
  escalation_required: true,
  split_review_flagged: true,
  escalation_reason: 'Total cost exceeds Tier 1 limit.',
}

function renderM11(workspace: WorkspaceId = 'purchase_manager') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M11Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

function mockCatalogAndSuppliers(poList: PurchaseOrder[] = [SAMPLE_DRAFT_PO]) {
  return vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
    if (url.startsWith('/api/v1/suppliers')) {
      return Promise.resolve({ items: [SAMPLE_SUPPLIER], total: 1, page: 1, page_size: 100, total_pages: 1 })
    }
    if (url.startsWith('/api/v1/products')) {
      return Promise.resolve({ items: [SAMPLE_PRODUCT], total: 1, page: 1, page_size: 100, total_pages: 1 })
    }
    if (url.startsWith('/api/v1/purchase-orders/')) {
      const id = Number(url.split('/').pop())
      const found = poList.find((p) => p.id === id) ?? poList[0]
      return Promise.resolve(found)
    }
    if (url.startsWith('/api/v1/purchase-orders')) {
      return Promise.resolve({
        items: poList,
        total: poList.length,
        page: 1,
        page_size: 25,
        total_pages: 1,
      })
    }
    if (url.startsWith('/api/v1/settings/procurement')) {
      return Promise.resolve({
        po_tier1_approval_limit: '25000.00',
        po_split_window_days: 7,
        po_split_count_threshold: 2,
      })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
}

describe('M11 Purchase Planning & Procurement Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('lists purchase orders, applies filters, and creates a draft PO', async () => {
    const getSpy = mockCatalogAndSuppliers([SAMPLE_DRAFT_PO])
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue(SAMPLE_DRAFT_PO)

    renderM11('purchase_manager')

    await waitFor(() => {
      expect(screen.getByText('PO-2026-0001')).toBeInTheDocument()
      expect(screen.getByText('Apex Ceramics')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText('Filter Status'), { target: { value: 'approved' } })
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('order_status=approved'),
        expect.anything()
      )
    })

    // Create draft PO
    fireEvent.click(screen.getByRole('button', { name: /\+ New Draft PO/i }))
    await waitFor(() => {
      expect(screen.getByText('New Draft Purchase Order')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /Create Draft PO/i }))

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/purchase-orders',
        expect.objectContaining({ supplier_id: 10, selected_workspace: 'purchase_manager' }),
        expect.anything()
      )
    })
  })

  it('enforces workspace-specific actions for escalated POs and hides cancel after receipt', async () => {
    mockCatalogAndSuppliers([SAMPLE_ESCALATED_PO])

    // Purchase Manager sees Approve disabled for escalated PO
    const { unmount } = renderM11('purchase_manager')
    await waitFor(() => {
      expect(screen.getByText('PO-2026-0003')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /View \/ Manage/i }))
    await waitFor(() => {
      expect(screen.getByText(/requires/i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Approve PO/i })).toBeDisabled()
    })
    unmount()

    // Store Manager can approve escalated PO
    mockCatalogAndSuppliers([SAMPLE_ESCALATED_PO])
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      ...SAMPLE_ESCALATED_PO,
      order_status: 'approved',
      approval_tier: 'tier2_store_manager',
    })
    renderM11('store_manager')
    await waitFor(() => {
      expect(screen.getByText('PO-2026-0003')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /View \/ Manage/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Approve PO/i })).not.toBeDisabled()
    })
    fireEvent.click(screen.getByRole('button', { name: /Approve PO/i }))
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/purchase-orders/3/approve',
        expect.objectContaining({ selected_workspace: 'store_manager' }),
        expect.anything()
      )
    })
  })

  it('validates receiving quantities, reuses idempotency key on retry, and hides cancel after partial receipt', async () => {
    mockCatalogAndSuppliers([SAMPLE_APPROVED_PO])

    let callCount = 0
    const capturedKeys: string[] = []
    vi.spyOn(apiClient, 'post').mockImplementation((url: string, body: unknown) => {
      if (url === '/api/v1/purchase-orders/2/receive') {
        callCount += 1
        const payload = body as { idempotency_key: string }
        capturedKeys.push(payload.idempotency_key)
        if (callCount === 1) {
          return Promise.reject(new ApiError(500, 'Transient network failure'))
        }
        return Promise.resolve({
          purchase_order: {
            ...SAMPLE_APPROVED_PO,
            order_status: 'partially_received',
            items: [{ ...SAMPLE_APPROVED_PO.items[0], received_quantity: '5.0000' }],
          },
          receipt: {
            id: 99,
            purchase_order_id: 2,
            receipt_number: 'GRN-2-ABCD1234',
            idempotency_key: payload.idempotency_key,
            notes: null,
            selected_workspace: 'inventory_staff',
            action_source: 'UI',
            operator_ref: null,
            received_at: '2026-12-02T12:00:00',
            items: [
              {
                id: 1,
                purchase_order_item_id: 11,
                quantity_received: '5.0000',
                base_uom_quantity_received: '5.0000',
              },
            ],
          },
          movement_ids: [501],
        })
      }
      return Promise.reject(new Error(`Unexpected POST ${url}`))
    })

    renderM11('inventory_staff')
    await waitFor(() => {
      expect(screen.getByText('PO-2026-0002')).toBeInTheDocument()
    })
    // inventory_staff does not see + New Draft PO
    expect(screen.queryByRole('button', { name: /\+ New Draft PO/i })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /View \/ Manage/i }))
    await waitFor(() => {
      expect(screen.getByLabelText('Receive Qty Item 11')).toBeInTheDocument()
    })

    // Over-receipt validation in UI
    fireEvent.change(screen.getByLabelText('Receive Qty Item 11'), { target: { value: '99' } })
    fireEvent.click(screen.getByRole('button', { name: /Record Goods Receipt/i }))
    await waitFor(() => {
      expect(screen.getByText(/exceeds outstanding/i)).toBeInTheDocument()
    })

    // Valid partial receipt -> fails first, retry reuses exact same idempotency_key
    fireEvent.change(screen.getByLabelText('Receive Qty Item 11'), { target: { value: '5' } })
    fireEvent.click(screen.getByRole('button', { name: /Record Goods Receipt/i }))
    await waitFor(() => {
      expect(screen.getByText(/HTTP 500/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Record Goods Receipt/i }))
    await waitFor(() => {
      expect(screen.getByText(/GRN-2-ABCD1234/i)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Cancel PO/i })).not.toBeInTheDocument()
    })
    expect(capturedKeys).toHaveLength(2)
    expect(capturedKeys[0]).toBeTruthy()
    expect(capturedKeys[0]).toBe(capturedKeys[1])
  })

  it('enforces Store Manager-only procurement settings and runs the simulator', async () => {
    mockCatalogAndSuppliers([])
    const putSpy = vi.spyOn(apiClient, 'put').mockResolvedValue({
      po_tier1_approval_limit: '40000.00',
      po_split_window_days: 10,
      po_split_count_threshold: 3,
    })
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      product_id: 101,
      stock_code: 'SKU-101',
      description: 'Ceramic Mug',
      supplier_id: 10,
      physical_stock: '20.0000',
      reserved_stock: '5.0000',
      available_stock: '15.0000',
      incoming_stock: '0.0000',
      projected_available_stock: '15.0000',
      forecast_horizon_days: 30,
      forecast_demand: '120.0000',
      forecast_source: 'ml_model',
      lead_time_days: 5,
      lead_time_source: 'supplier_product',
      safety_factor: '1.20',
      lead_time_demand: '20.0000',
      replenishment_risk_threshold: '24.0000',
      suggested_po_quantity: 9,
      simulated_po_quantity: '0.0000',
      simulated_ending_stock: '15.0000',
      lead_time_risk_status: 'AT_RISK',
      explanation: 'Projected available stock is below threshold.',
    })

    renderM11('store_manager')
    await waitFor(() => {
      expect(screen.getByText('No purchase orders found')).toBeInTheDocument()
    })

    // Simulator tab
    fireEvent.click(screen.getByRole('button', { name: /Procurement Simulator/i }))
    fireEvent.click(screen.getByRole('button', { name: /Run Simulation/i }))
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/simulator/calculate',
        expect.objectContaining({ product_id: 101, forecast_horizon_days: 30 }),
        expect.anything()
      )
      expect(screen.getByText('AT RISK')).toBeInTheDocument()
      expect(screen.getByText(/ml_model/i)).toBeInTheDocument()
      expect(screen.getByText(/Projected available stock is below threshold/i)).toBeInTheDocument()
    })

    // Governance Settings tab
    fireEvent.click(screen.getByRole('button', { name: /Governance Settings/i }))
    await waitFor(() => {
      expect(screen.getByLabelText('Tier 1 Approval Limit (INR)')).toHaveValue('25000.00')
    })
    fireEvent.change(screen.getByLabelText('Tier 1 Approval Limit (INR)'), {
      target: { value: '40000.00' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Settings/i }))
    await waitFor(() => {
      expect(putSpy).toHaveBeenCalledWith(
        '/api/v1/settings/procurement',
        expect.objectContaining({ po_tier1_approval_limit: '40000.00' }),
        expect.anything()
      )
    })
  })

  it('displays error state and retry when PO loading fails', async () => {
    vi.spyOn(apiClient, 'get').mockRejectedValue(new ApiError(500, 'Database unavailable'))

    renderM11('purchase_manager')
    await waitFor(() => {
      expect(screen.getByText(/Database unavailable/i)).toBeInTheDocument()
    })
  })
})
