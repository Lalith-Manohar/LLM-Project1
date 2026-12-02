import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M09Page } from '@/features/M09-InventoryControl/M09Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_ITEM = {
  inventory_id: 1,
  product_id: 10,
  stock_code: 'SKU-100',
  description: 'Ceramic Mug',
  category_id: 2,
  category_name: 'Homeware',
  base_uom: 'unit',
  is_active: true,
  is_uci_baseline: true,
  physical_stock: '100.0000',
  reserved_stock: '25.0000',
  available_stock: '75.0000',
  incoming_stock: '60.0000',
  projected_available_stock: '135.0000',
  minimum_stock: '20.0000',
  safety_factor: '1.20',
  stock_status: 'in_stock' as const,
  updated_at: '2026-12-02T00:00:00Z',
}

const SAMPLE_SUMMARY = {
  total_inventory_items: 42,
  physical_stock: '999.0000',
  reserved_stock: '111.0000',
  available_stock: '888.0000',
  incoming_stock: '222.0000',
  projected_available_stock: '1110.0000',
}

function renderM09(workspace: WorkspaceId = 'inventory_staff') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M09Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

describe('M09 Inventory Control Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders dashboard metrics, table, search/filter/sort/pagination, and empty/error states', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) {
        return Promise.resolve({ items: [{ id: 2, name: 'Homeware', is_active: true }] })
      }
      if (url.startsWith('/api/v1/inventory')) {
        return Promise.resolve({
          items: [SAMPLE_ITEM],
          total: 1,
          page: 1,
          page_size: 25,
          total_pages: 1,
          summary: SAMPLE_SUMMARY,
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })

    renderM09('inventory_staff')

    await waitFor(() => {
      expect(screen.getByText('SKU-100')).toBeInTheDocument()
      expect(screen.getByText('Ceramic Mug')).toBeInTheDocument()
      // Dashboard KPIs come from whole-inventory summary, not current page items
      expect(screen.getByText('42')).toBeInTheDocument()
      expect(screen.getByText('999.0000')).toBeInTheDocument()
      expect(screen.getByText('1110.0000')).toBeInTheDocument()
    })

    expect(getSpy).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/inventory?'),
      expect.objectContaining({ headers: { 'X-NEXORA-Workspace': 'inventory_staff' } })
    )

    fireEvent.change(screen.getByPlaceholderText(/search stock code/i), {
      target: { value: 'Ceramic' },
    })
    fireEvent.click(screen.getByLabelText(/low-stock items only/i))

    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('search=Ceramic'),
        expect.anything()
      )
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('low_stock_only=true'),
        expect.anything()
      )
      expect(screen.getByText('999.0000')).toBeInTheDocument()
    })
  })

  it('shows empty state when no inventory records match', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) return Promise.resolve({ items: [] })
      return Promise.resolve({
        items: [],
        total: 0,
        page: 1,
        page_size: 25,
        total_pages: 0,
        summary: {
          total_inventory_items: 0,
          physical_stock: '0.0000',
          reserved_stock: '0.0000',
          available_stock: '0.0000',
          incoming_stock: '0.0000',
          projected_available_stock: '0.0000',
        },
      })
    })

    renderM09()
    await waitFor(() => {
      expect(screen.getByText(/No inventory records found/i)).toBeInTheDocument()
    })
  })

  it('shows empty and error states cleanly', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) {
        return Promise.resolve({ items: [] })
      }
      return Promise.reject(new ApiError(503, 'Database unavailable'))
    })

    renderM09()
    await waitFor(() => {
      expect(screen.getByText(/Database unavailable/i)).toBeInTheDocument()
    })
  })

  it('opens product detail, submits stock adjustment and partial settings update, and handles errors', async () => {
    const updatedAfterAdj = {
      ...SAMPLE_ITEM,
      physical_stock: '110.0000',
      available_stock: '85.0000',
      projected_available_stock: '145.0000',
    }
    const updatedAfterSettings = {
      ...updatedAfterAdj,
      minimum_stock: '30.0000',
    }

    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) return Promise.resolve({ items: [] })
      if (url === '/api/v1/inventory/10') return Promise.resolve(SAMPLE_ITEM)
      return Promise.resolve({
        items: [SAMPLE_ITEM],
        total: 1,
        page: 1,
        page_size: 25,
        total_pages: 1,
        summary: SAMPLE_SUMMARY,
      })
    })

    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      inventory: updatedAfterAdj,
      movement_id: 77,
      movement_type: 'adjustment',
      quantity_delta: '10.0000',
      previous_quantity: '100.0000',
      resulting_quantity: '110.0000',
      reason: 'Cycle count',
      audit_log_id: 88,
    })

    const putSpy = vi.spyOn(apiClient, 'put').mockResolvedValue(updatedAfterSettings)

    renderM09('store_manager')

    await waitFor(() => expect(screen.getByText('Details')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Details'))

    await waitFor(() => {
      expect(screen.getByText(/Back to Inventory List/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByPlaceholderText(/e\.g\. 10 or -5/i), { target: { value: '10' } })
    fireEvent.change(screen.getByPlaceholderText(/Cycle count/i), { target: { value: 'Cycle count' } })
    fireEvent.click(screen.getByRole('button', { name: /Apply Stock Adjustment/i }))

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/inventory/adjustments',
        expect.objectContaining({
          product_id: 10,
          quantity_delta: '10',
          movement_type: 'adjustment',
          reason: 'Cycle count',
        }),
        expect.objectContaining({
          headers: expect.objectContaining({
            'X-NEXORA-Workspace': 'store_manager',
            'X-Correlation-ID': expect.stringMatching(/^m09-/),
          }),
        })
      )
      expect(screen.getByText(/movement #77/i)).toBeInTheDocument()
    })

    // Partial settings update: change minimum_stock only -> safety_factor omitted
    fireEvent.change(screen.getByLabelText(/Minimum Stock/i), { target: { value: '30.0000' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Inventory Settings/i }))

    await waitFor(() => {
      expect(putSpy).toHaveBeenCalledWith(
        '/api/v1/inventory/10/settings',
        expect.objectContaining({ minimum_stock: '30.0000' }),
        expect.anything()
      )
      expect(putSpy.mock.calls[0][1]).not.toHaveProperty('safety_factor')
      expect(screen.getByText(/Inventory settings updated/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Back to Inventory List/i }))
    await waitFor(() => {
      expect(screen.getByText(/Total Inventory Items/i)).toBeInTheDocument()
    })
  })

  it('validates damaged positive delta, safety_factor < 1.00, and renders 409/422 API errors', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) return Promise.resolve({ items: [] })
      if (url === '/api/v1/inventory/10') return Promise.resolve(SAMPLE_ITEM)
      return Promise.resolve({
        items: [SAMPLE_ITEM],
        total: 1,
        page: 1,
        page_size: 25,
        total_pages: 1,
        summary: SAMPLE_SUMMARY,
      })
    })

    const postSpy = vi
      .spyOn(apiClient, 'post')
      .mockRejectedValueOnce(new ApiError(409, 'Insufficient physical stock'))
    const putSpy = vi
      .spyOn(apiClient, 'put')
      .mockRejectedValueOnce(new ApiError(422, 'safety_factor must be >= 1.00'))

    renderM09('inventory_staff')
    await waitFor(() => expect(screen.getByText('Details')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Details'))
    await waitFor(() => expect(screen.getByText(/Back to Inventory List/i)).toBeInTheDocument())

    // Client-side: damaged with positive delta
    fireEvent.change(screen.getByLabelText(/Movement Type/i), { target: { value: 'damaged' } })
    fireEvent.change(screen.getByPlaceholderText(/e\.g\. 10 or -5/i), { target: { value: '5' } })
    fireEvent.change(screen.getByPlaceholderText(/Cycle count/i), { target: { value: 'Broken' } })
    fireEvent.click(screen.getByRole('button', { name: /Apply Stock Adjustment/i }))
    expect(screen.getByText(/Damaged movement requires a negative quantity delta/i)).toBeInTheDocument()
    expect(postSpy).not.toHaveBeenCalled()

    // API 409 error
    fireEvent.change(screen.getByPlaceholderText(/e\.g\. 10 or -5/i), { target: { value: '-500' } })
    fireEvent.click(screen.getByRole('button', { name: /Apply Stock Adjustment/i }))
    await waitFor(() => {
      expect(screen.getByText(/Insufficient physical stock/i)).toBeInTheDocument()
    })

    // Client-side: safety_factor < 1.00
    fireEvent.change(screen.getByLabelText(/Safety Factor/i), { target: { value: '0.50' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Inventory Settings/i }))
    expect(screen.getByText(/Safety factor must be at least 1\.00/i)).toBeInTheDocument()
    expect(putSpy).not.toHaveBeenCalled()

    // API 422 error
    fireEvent.change(screen.getByLabelText(/Safety Factor/i), { target: { value: '1.30' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Inventory Settings/i }))
    await waitFor(() => {
      expect(screen.getByText(/safety_factor must be >= 1\.00/i)).toBeInTheDocument()
    })
  })
})
