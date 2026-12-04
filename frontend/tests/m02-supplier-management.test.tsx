import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider, useWorkspace } from '@/contexts/WorkspaceContext'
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

  it('clears optional supplier fields on edit and reloads on workspace switch', async () => {
    vi.mocked(m02Api.updateSupplier).mockResolvedValue({
      id: 1,
      supplier_name: 'Alpha Supply',
      contact_person: null,
      email: null,
      phone: null,
      address: null,
      lead_time_days: null,
      is_active: true,
      created_at: '2026-12-01T00:00:00',
      updated_at: '2026-12-02T00:00:00',
    })

    function WorkspaceSwitchHarness() {
      const { setWorkspace } = useWorkspace()
      return (
        <div>
          <button type="button" onClick={() => setWorkspace('purchase_manager')}>
            Switch to Purchase
          </button>
          <M02Page />
        </div>
      )
    }

    render(
      <MemoryRouter>
        <WorkspaceProvider initialWorkspace="store_manager">
          <WorkspaceSwitchHarness />
        </WorkspaceProvider>
      </MemoryRouter>
    )

    expect(await screen.findByText('Alpha Supply')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mappings' }))
    await waitFor(() => expect(m02Api.listSupplierProducts).toHaveBeenCalledWith(1, false, 'store_manager'))

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    fireEvent.change(screen.getByPlaceholderText('Contact Person'), { target: { value: '' } })
    fireEvent.change(screen.getByPlaceholderText('Email'), { target: { value: '' } })
    fireEvent.change(screen.getByPlaceholderText('Phone'), { target: { value: '' } })
    fireEvent.change(screen.getByPlaceholderText('Lead Time (d)'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(m02Api.updateSupplier).toHaveBeenCalledWith(
        1,
        {
          supplier_name: 'Alpha Supply',
          contact_person: null,
          email: null,
          phone: null,
          lead_time_days: null,
        },
        'store_manager'
      )
    })

    fireEvent.click(screen.getByRole('button', { name: 'Switch to Purchase' }))
    await waitFor(() => {
      expect(m02Api.listSuppliers).toHaveBeenLastCalledWith(
        { search: undefined, is_active: undefined },
        'purchase_manager'
      )
      expect(m02Api.listSupplierProducts).toHaveBeenLastCalledWith(1, false, 'purchase_manager')
    })
  })
})
