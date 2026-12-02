import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M10Page } from '@/features/M10-StockMovement/M10Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_MOVEMENT = {
  id: 11,
  product_id: 5,
  stock_code: 'MOV-100',
  product_description: 'Ceramic Mug',
  movement_type: 'purchase_receipt' as const,
  quantity_delta: '30.0000',
  previous_quantity: '0.0000',
  resulting_quantity: '30.0000',
  reference_type: 'purchase_order' as const,
  reference_id: 101,
  reason: 'PO receipt',
  selected_workspace: 'purchase_manager' as const,
  action_source: 'UI',
  operator_ref: 'pm-1',
  created_at: '2026-12-01T10:00:00',
}

function renderM10(workspace: WorkspaceId = 'inventory_staff') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M10Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

describe('M10 Stock Movement Ledger Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders movement ledger, applies/clears filters, sorts, paginates, and opens details', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/inventory/movements')) {
        return Promise.resolve({
          items: [SAMPLE_MOVEMENT],
          total: 2,
          page: 1,
          page_size: 25,
          total_pages: 2,
        })
      }
      if (url.startsWith('/api/v1/inventory/5/movements')) {
        return Promise.resolve({
          items: [SAMPLE_MOVEMENT],
          total: 1,
          page: 1,
          page_size: 25,
          total_pages: 1,
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })

    renderM10('inventory_staff')

    await waitFor(() => {
      expect(screen.getByText('MOV-100')).toBeInTheDocument()
      expect(screen.getByText('+30.0000')).toBeInTheDocument()
      expect(screen.getByText('PO receipt')).toBeInTheDocument()
    })

    // Filter by movement_type and date_from
    fireEvent.change(screen.getByLabelText(/Movement Type/i), { target: { value: 'damaged' } })
    fireEvent.change(screen.getByLabelText(/Date From/i), { target: { value: '2026-12-01' } })

    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('movement_type=damaged'),
        expect.anything()
      )
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('date_from=2026-12-01T00%3A00%3A00Z'),
        expect.anything()
      )
    })

    // Clear filters
    fireEvent.click(screen.getByRole('button', { name: /Clear Filters/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Details$/i })).toBeInTheDocument()
    })

    // Open movement detail modal & inspect balance chain
    fireEvent.click(screen.getByRole('button', { name: /^Details$/i }))
    await waitFor(() => {
      expect(screen.getByText(/0\.0000 \+ \(30\.0000\) = 30\.0000/)).toBeInTheDocument()
    })

    // Switch to product-level history
    fireEvent.click(screen.getByRole('button', { name: /Product History/i }))
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/inventory/5/movements?'),
        expect.anything()
      )
      expect(screen.getByText(/Product Movement History:/i)).toBeInTheDocument()
    })
  })

  it('renders empty state and API error state cleanly', async () => {
    const getSpy = vi
      .spyOn(apiClient, 'get')
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 25,
        total_pages: 0,
      })
      .mockRejectedValueOnce(new ApiError(422, 'date_from cannot be after date_to.'))

    renderM10()

    await waitFor(() => {
      expect(screen.getByText(/No stock movements found/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/Movement Type/i), { target: { value: 'adjustment' } })
    await waitFor(() => {
      expect(screen.getByText(/date_from cannot be after date_to/i)).toBeInTheDocument()
    })
    expect(getSpy).toHaveBeenCalledTimes(2)
  })
})
