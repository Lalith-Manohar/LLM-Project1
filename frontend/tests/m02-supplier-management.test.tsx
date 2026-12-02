import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M02Page } from '@/features/M02-SupplierManagement/M02Page'
import { m02Api } from '@/features/M02-SupplierManagement/services/m02Api'

vi.mock('@/features/M02-SupplierManagement/services/m02Api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/features/M02-SupplierManagement/services/m02Api')>()
  return {
    ...actual,
    m02Api: {
      listSuppliers: vi.fn(),
      createSupplier: vi.fn(),
      updateSupplier: vi.fn(),
      setSupplierStatus: vi.fn(),
      listSupplierProducts: vi.fn(),
      createSupplierProduct: vi.fn(),
      updateSupplierProduct: vi.fn(),
      setSupplierProductStatus: vi.fn(),
    },
  }
})

describe('M02 Supplier Management', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(m02Api.listSuppliers).mockResolvedValue({
      items: [
        {
          id: 1,
          supplier_name: 'Alpha Supply',
          contact_person: 'Asha',
          email: 'asha@alpha.test',
          phone: '99999',
          address: null,
          lead_time_days: 7,
          is_active: true,
          created_at: '2026-12-01T00:00:00',
          updated_at: '2026-12-01T00:00:00',
        },
      ],
      total: 1,
      page: 1,
      page_size: 25,
    })
    vi.mocked(m02Api.listSupplierProducts).mockResolvedValue([
      {
        id: 10,
        supplier_id: 1,
        product_id: 42,
        supplier_product_code: 'SUP-42',
        purchase_price: '125.00',
        currency_code: 'INR',
        lead_time_days: 3,
        minimum_order_quantity: '2.0000',
        uom_code: 'unit',
        is_preferred: true,
        is_active: true,
        effective_from: '2026-12-01T00:00:00',
        effective_to: null,
      },
    ])
  })

  it('renders supplier directory and loads supplier-product mappings', async () => {
    render(
      <MemoryRouter>
        <WorkspaceProvider>
          <M02Page />
        </WorkspaceProvider>
      </MemoryRouter>
    )

    expect(await screen.findByText('Alpha Supply')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mappings' }))
    await waitFor(() => {
      expect(screen.getByText('#42')).toBeInTheDocument()
      expect(screen.getByText('INR 125.00')).toBeInTheDocument()
    })
  })
})
