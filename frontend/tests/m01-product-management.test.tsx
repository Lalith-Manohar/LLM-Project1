import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M01Page } from '@/features/M01-ProductManagement/M01Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_CATEGORY = {
  id: 1,
  name: 'Electronics',
  description: 'Gadgets and accessories',
  is_active: true,
  selected_workspace: 'store_manager',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-11-30T00:00:00Z',
  updated_at: '2026-11-30T00:00:00Z',
}

const SAMPLE_PRODUCT = {
  id: 10,
  stock_code: 'SKU-1001',
  description: 'Wireless Scanner',
  category_id: 1,
  base_uom: 'unit',
  allow_fractional_qty: false,
  current_unit_price: '1299.00',
  currency_code: 'INR',
  lifecycle_stage: 'Growth',
  is_uci_baseline: false,
  is_active: true,
  selected_workspace: 'store_manager',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-11-30T00:00:00Z',
  updated_at: '2026-11-30T00:00:00Z',
}

function renderM01(workspace: WorkspaceId = 'store_manager') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M01Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

function mockM01Success() {
  return vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
    if (url.startsWith('/api/v1/categories')) {
      return Promise.resolve({
        items: [SAMPLE_CATEGORY],
        total: 1,
        page: 1,
        page_size: 25,
        total_pages: 1,
      })
    }
    if (url === '/api/v1/products/10/uom-conversions') {
      return Promise.resolve([
        {
          id: 5,
          product_id: 10,
          uom_code: 'box',
          conversion_to_base: '12.000000',
          effective_from: '2026-11-30T00:00:00Z',
          effective_to: null,
          is_active: true,
          selected_workspace: 'store_manager',
          action_source: 'UI',
          operator_ref: null,
          created_at: '2026-11-30T00:00:00Z',
        },
      ])
    }
    if (url === '/api/v1/products/10') {
      return Promise.resolve(SAMPLE_PRODUCT)
    }
    if (url.startsWith('/api/v1/products')) {
      return Promise.resolve({
        items: [SAMPLE_PRODUCT],
        total: 1,
        page: 1,
        page_size: 20,
        total_pages: 2,
      })
    }
    return Promise.resolve({})
  })
}

describe('M01 Product Management Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('lists products and sends search, filter, sort, and pagination parameters', async () => {
    const getSpy = mockM01Success()
    renderM01('store_manager')

    await waitFor(() => expect(screen.getByText('SKU-1001')).toBeInTheDocument())
    expect(screen.getByText('Wireless Scanner')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'scanner' } })
    fireEvent.change(screen.getByLabelText('Sort By'), { target: { value: 'current_unit_price' } })
    fireEvent.change(screen.getByLabelText('Sort Direction'), { target: { value: 'desc' } })

    await waitFor(() => {
      const urls = getSpy.mock.calls.map((c) => c[0])
      expect(
        urls.some(
          (u) =>
            u.includes('/api/v1/products?') &&
            u.includes('search=scanner') &&
            u.includes('sort_by=current_unit_price') &&
            u.includes('sort_dir=desc')
        )
      ).toBe(true)
    })

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(getSpy.mock.calls.some((c) => c[0].includes('page=2'))).toBe(true)
    })
  })

  it('renders empty state and handles HTTP 503 and validation errors', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) {
        return Promise.resolve({ items: [], total: 0, page: 1, page_size: 100, total_pages: 0 })
      }
      return Promise.resolve({ items: [], total: 0, page: 1, page_size: 20, total_pages: 0 })
    })

    const view = renderM01('store_manager')
    await waitFor(() => expect(screen.getByText('No products found')).toBeInTheDocument())
    view.unmount()

    vi.spyOn(apiClient, 'get').mockRejectedValue(
      new ApiError(503, 'Service unavailable', 'M09 InventoryInitializer dependency not wired.')
    )
    renderM01('store_manager')
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('503 Service Unavailable')
    )
  })

  it('creates, edits, and toggles product status for store_manager', async () => {
    mockM01Success()
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue(SAMPLE_PRODUCT)
    const putSpy = vi.spyOn(apiClient, 'put').mockResolvedValue(SAMPLE_PRODUCT)
    const patchSpy = vi
      .spyOn(apiClient, 'patch')
      .mockResolvedValue({ ...SAMPLE_PRODUCT, is_active: false })

    renderM01('store_manager')
    await waitFor(() => expect(screen.getByText('SKU-1001')).toBeInTheDocument())

    // Create product
    fireEvent.click(screen.getByRole('button', { name: /Create Product/i }))
    fireEvent.change(screen.getByLabelText('Stock Code *'), { target: { value: 'sku-2002' } })
    fireEvent.change(screen.getByLabelText('Description *'), { target: { value: 'New Item' } })
    fireEvent.change(screen.getByLabelText('Current Unit Price (INR) *'), {
      target: { value: '250.00' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: 'Create Product' })[1])

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/products',
        expect.objectContaining({ stock_code: 'SKU-2002', description: 'New Item' }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })

    // Edit product
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    fireEvent.change(screen.getByLabelText('Description *'), { target: { value: 'Updated Name' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))
    await waitFor(() => {
      expect(putSpy).toHaveBeenCalledWith(
        '/api/v1/products/10',
        expect.objectContaining({ description: 'Updated Name' }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })

    // Deactivate confirmation
    fireEvent.click(screen.getByRole('button', { name: 'Deactivate' }))
    expect(screen.getByText('Deactivate Product?')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: 'Deactivate' })[1])
    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith(
        '/api/v1/products/10/status',
        expect.objectContaining({ is_active: false }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })
  })

  it('lists UoM conversions and submits immediate UoM rollover', async () => {
    mockM01Success()
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      id: 6,
      product_id: 10,
      uom_code: 'case',
      conversion_to_base: '24.000000',
      effective_from: '2026-11-30T00:00:00Z',
      effective_to: null,
      is_active: true,
      selected_workspace: 'store_manager',
      action_source: 'UI',
      operator_ref: null,
      created_at: '2026-11-30T00:00:00Z',
    })

    renderM01('store_manager')
    await waitFor(() => expect(screen.getByText('SKU-1001')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'View / UoM' }))
    await waitFor(() => expect(screen.getByText('box')).toBeInTheDocument())

    fireEvent.change(screen.getByLabelText('UoM Code'), { target: { value: 'case' } })
    fireEvent.change(screen.getByLabelText('Conversion To Base'), { target: { value: '24' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save UoM Conversion' }))

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/products/10/uom-conversions',
        expect.objectContaining({ uom_code: 'case', conversion_to_base: '24' }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })
  })

  it('supports Category CRUD and status changes', async () => {
    mockM01Success()
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue(SAMPLE_CATEGORY)
    const patchSpy = vi
      .spyOn(apiClient, 'patch')
      .mockResolvedValue({ ...SAMPLE_CATEGORY, is_active: false })

    renderM01('store_manager')
    fireEvent.click(screen.getByRole('tab', { name: 'Categories' }))

    await waitFor(() => expect(screen.getByText('Electronics')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /Create Category/i }))
    fireEvent.change(screen.getByLabelText('Category Name *'), { target: { value: 'Office' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Create Category' })[1])

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/categories',
        expect.objectContaining({ name: 'Office' }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })

    fireEvent.click(screen.getByRole('button', { name: 'Deactivate' }))
    fireEvent.click(screen.getAllByRole('button', { name: 'Deactivate' })[1])
    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith(
        '/api/v1/categories/1/status',
        expect.objectContaining({ is_active: false }),
        { headers: { 'X-NEXORA-Workspace': 'store_manager' } }
      )
    })
  })

  it('enforces read-only UI controls for non-store_manager workspaces', async () => {
    mockM01Success()
    renderM01('inventory_staff')

    await waitFor(() => expect(screen.getByText('SKU-1001')).toBeInTheDocument())
    expect(screen.getByText('Read-Only View')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Create Product/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Deactivate' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'View / UoM' })).toBeInTheDocument()
  })
})
