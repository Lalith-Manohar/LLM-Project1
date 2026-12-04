import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M16Page } from '@/features/M16-ReturnIntelligence/M16Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { ReturnRecord } from '@/features/M16-ReturnIntelligence/types'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_ORDER = {
  id: 12,
  order_number: 'ORD-2026-0012',
  customer_id: 1,
  order_status: 'fulfilled',
  order_demand_type: 'recurring_replenishment',
  requested_delivery_date: '2026-12-01',
  is_censored_demand: false,
  inventory_deducted: true,
  currency_code: 'INR',
  subtotal: '600.00',
  notes: null,
  confirmed_at: '2026-12-01T09:00:00',
  cancelled_at: null,
  created_at: '2026-12-01T09:00:00',
  items: [
    {
      id: 41,
      order_id: 12,
      product_id: 101,
      uom_code: 'unit',
      quantity: '5.0000',
      fulfilled_quantity: '5.0000',
      base_uom_quantity: '5.0000',
      base_uom_fulfilled_quantity: '5.0000',
      unit_price: '120.00',
      line_total: '600.00',
    },
  ],
  fulfillments: [],
}

const SAMPLE_RETURN: ReturnRecord = {
  id: 7,
  return_number: 'RMA-2026-0007',
  idempotency_key: 'ret-idem-007',
  order_id: 12,
  sale_id: null,
  invoice_id: null,
  return_status: 'completed',
  currency_code: 'INR',
  total_refund_amount: '240.00',
  selected_workspace: 'store_manager',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-12-04T10:00:00',
  completed_at: '2026-12-04T10:00:00',
  items: [
    {
      id: 71,
      return_id: 7,
      order_id: 12,
      order_item_id: 41,
      product_id: 101,
      uom_code: 'unit',
      quantity: '2.0000',
      base_uom_conversion_factor: '1.000000',
      base_uom_quantity: '2.0000',
      unit_price: '120.00',
      line_refund: '240.00',
      return_classification: 'excess_stock',
      disposition: 'restock',
      reason: 'Customer over-ordered',
    },
  ],
}

const SAMPLE_SUMMARY = {
  total_returns: 1,
  total_returned_units: '2.0000',
  restocked_units: '2.0000',
  damaged_units: '0.0000',
  total_refund_amount: '240.00',
  currency_code: 'INR',
  sku_breakdown: [],
}

function renderM16(workspace: WorkspaceId = 'store_manager') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M16Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

function mockM16Gets(returnList: ReturnRecord[] = [SAMPLE_RETURN]) {
  return vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
    if (url.startsWith('/api/v1/orders')) {
      return Promise.resolve({ items: [SAMPLE_ORDER], total: 1, page: 1, page_size: 100 })
    }
    if (url.startsWith('/api/v1/products')) {
      return Promise.resolve({
        items: [{ id: 101, stock_code: 'RET-101', description: 'Steel Bottle', is_active: true }],
        total: 1,
      })
    }
    if (url.startsWith('/api/v1/intelligence/returns/summary')) {
      return Promise.resolve(SAMPLE_SUMMARY)
    }
    if (url.startsWith('/api/v1/returns/')) {
      return Promise.resolve(returnList[0])
    }
    if (url.startsWith('/api/v1/returns')) {
      return Promise.resolve({
        items: returnList,
        total: returnList.length,
        page: 1,
        page_size: 25,
        total_pages: 1,
      })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
}

describe('M16 Returns Management Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders summary, filters history, opens details, and creates a return with idempotency retry reuse', async () => {
    const getSpy = mockM16Gets([SAMPLE_RETURN])

    let postCount = 0
    const capturedKeys: string[] = []
    vi.spyOn(apiClient, 'post').mockImplementation((url: string, body: unknown) => {
      if (url === '/api/v1/returns') {
        postCount += 1
        const payload = body as { idempotency_key: string }
        capturedKeys.push(payload.idempotency_key)
        if (postCount === 1) {
          return Promise.reject(new ApiError(500, 'Transient server failure'))
        }
        return Promise.resolve(SAMPLE_RETURN)
      }
      return Promise.reject(new Error(`Unexpected POST ${url}`))
    })

    renderM16('store_manager')

    await waitFor(() => {
      expect(screen.getByText('RMA-2026-0007')).toBeInTheDocument()
      expect(screen.getByText('INR 240.00')).toBeInTheDocument()
    })

    // Filter by disposition
    fireEvent.change(screen.getByLabelText('Filter Disposition'), { target: { value: 'damaged' } })
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('disposition=damaged'),
        expect.anything()
      )
    })

    // Open Create Return modal
    fireEvent.click(screen.getByRole('button', { name: /\+ Create Return/i }))
    await waitFor(() => {
      expect(screen.getByText('Create Customer Return')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText('Fulfilled Order'), { target: { value: '12' } })
    fireEvent.change(screen.getByLabelText('Return Classification'), {
      target: { value: 'defective' },
    })
    expect(screen.getByLabelText('Warehouse Disposition')).toBeDisabled()
    expect(screen.getByLabelText('Warehouse Disposition')).toHaveValue('damaged')

    fireEvent.change(screen.getByLabelText('Return Quantity'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Return Reason'), { target: { value: 'Damaged seal' } })

    // First submit fails -> retry reuses exact same idempotency_key
    fireEvent.click(screen.getByRole('button', { name: /Submit Return/i }))
    await waitFor(() => {
      expect(screen.getByText(/Transient server failure/i)).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /Submit Return/i }))
    await waitFor(() => {
      expect(screen.getByText(/completed\. Refund:/i)).toBeInTheDocument()
      expect(screen.getAllByText(/RMA-2026-0007/i).length).toBeGreaterThan(0)
    })
    expect(capturedKeys).toHaveLength(2)
    expect(capturedKeys[0]).toBeTruthy()
    expect(capturedKeys[0]).toBe(capturedKeys[1])
  })

  it('restricts purchase_manager workspace and displays API error state', async () => {
    const { unmount } = renderM16('purchase_manager')
    await waitFor(() => {
      expect(screen.getByText(/Access restricted/i)).toBeInTheDocument()
    })
    unmount()

    vi.spyOn(apiClient, 'get').mockRejectedValue(new ApiError(500, 'Returns DB offline'))
    renderM16('finance_staff')
    await waitFor(() => {
      expect(screen.getByText(/Returns DB offline/i)).toBeInTheDocument()
    })
  })
})
