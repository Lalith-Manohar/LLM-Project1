import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M04Page } from '@/features/M04-SalesManagement/M04Page'
import { m04Api } from '@/features/M04-SalesManagement/services/m04Api'

vi.mock('@/features/M04-SalesManagement/services/m04Api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/features/M04-SalesManagement/services/m04Api')>()
  return {
    ...actual,
    m04Api: {
      listSales: vi.fn(),
      getSummary: vi.fn(),
      createSale: vi.fn(),
      reverseSale: vi.fn(),
    },
  }
})

describe('M04 Sales Management', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(m04Api.listSales).mockResolvedValue({
      items: [
        {
          id: 1,
          invoice_number: 'SALE-OP-001',
          order_id: null,
          customer_id: 2,
          transaction_date: '2026-12-01T00:00:00',
          country: 'India',
          transaction_type: 'standard',
          source_origin: 'operational',
          currency_code: 'INR',
          tax_rate: '18.00',
          tax_amount: '36.00',
          total_amount: '236.00',
          status: 'completed',
          created_at: '2026-12-01T00:00:00',
          items: [],
        },
      ],
      total: 1,
      page: 1,
      page_size: 25,
    })
    vi.mocked(m04Api.getSummary).mockResolvedValue({
      source_origin: 'operational',
      currency_code: 'INR',
      gross_units: '2.0000',
      cancellation_units: '0.0000',
      return_units: '0.0000',
      net_units: '2.0000',
      net_revenue: '236.00',
      transaction_count: 1,
    })
  })

  it('renders sales summary and operational invoice list', async () => {
    render(
      <MemoryRouter>
        <WorkspaceProvider>
          <M04Page />
        </WorkspaceProvider>
      </MemoryRouter>
    )

    expect(await screen.findByText('SALE-OP-001')).toBeInTheDocument()
    expect(screen.getAllByText('INR 236.00', { exact: false }).length).toBeGreaterThanOrEqual(1)
  })
})
