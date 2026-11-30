import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M05Page } from '@/features/M05-OrderManagement/M05Page'
import { m05Api } from '@/features/M05-OrderManagement/services/m05Api'

vi.mock('@/features/M05-OrderManagement/services/m05Api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/features/M05-OrderManagement/services/m05Api')>()
  return {
    ...actual,
    m05Api: {
      listOrders: vi.fn(),
      createOrder: vi.fn(),
      confirmOrder: vi.fn(),
      fulfillOrder: vi.fn(),
      reverseFulfillment: vi.fn(),
      cancelOrder: vi.fn(),
    },
  }
})

describe('M05 Order Management', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(m05Api.listOrders).mockResolvedValue({
      items: [
        {
          id: 1,
          order_number: 'ORD-001',
          customer_id: 2,
          order_status: 'confirmed',
          order_demand_type: 'contract',
          requested_delivery_date: null,
          is_censored_demand: false,
          inventory_deducted: false,
          currency_code: 'INR',
          subtotal: '200.00',
          notes: null,
          confirmed_at: '2026-12-01T00:00:00',
          cancelled_at: null,
          created_at: '2026-12-01T00:00:00',
          items: [
            {
              id: 10,
              order_id: 1,
              product_id: 5,
              uom_code: 'unit',
              quantity: '4.0000',
              fulfilled_quantity: '0.0000',
              base_uom_quantity: '4.0000',
              base_uom_fulfilled_quantity: '0.0000',
              unit_price: '50.00',
              line_total: '200.00',
            },
          ],
          fulfillments: [],
        },
      ],
      total: 1,
      page: 1,
      page_size: 25,
    })
  })

  it('renders orders table with confirm/fulfill/cancel actions', async () => {
    render(
      <MemoryRouter>
        <WorkspaceProvider>
          <M05Page />
        </WorkspaceProvider>
      </MemoryRouter>
    )

    expect(await screen.findByText('ORD-001')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Fulfill Remaining' })).toBeInTheDocument()
  })
})
