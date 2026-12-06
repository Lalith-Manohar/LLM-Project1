import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ApiError } from '@/services/api/client'
import { reportsApi } from '@/services/reportsApi'
import { ReportsExportsPage } from '@/system/ReportsExportsPage'
import type { ReportPreviewResponse } from '@/types/sys04'

const mockUseWorkspace = vi.fn()

vi.mock('@/contexts/WorkspaceContext', () => ({
  useWorkspace: () => mockUseWorkspace(),
}))

vi.mock('@/services/reportsApi', () => ({
  reportsApi: {
    previewReport: vi.fn(),
    exportReport: vi.fn(),
  },
}))

function makePreview(total = 2): ReportPreviewResponse {
  return {
    report_type: 'inventory',
    columns: ['stock_code', 'current_quantity', 'available_quantity'],
    items: [
      { stock_code: 'SKU-1', current_quantity: '25.0000', available_quantity: '20.0000' },
      { stock_code: 'SKU-2', current_quantity: '10.0000', available_quantity: '8.0000' },
    ],
    total,
    limit: 25,
    offset: 0,
  }
}

describe('SYS-04 Reports & Exports Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'store_manager' })
    URL.createObjectURL = vi.fn(() => 'blob:mock-url')
    URL.revokeObjectURL = vi.fn()
  })

  it('renders loading, populated preview, report selection, filters, and pagination', async () => {
    vi.mocked(reportsApi.previewReport).mockResolvedValue(makePreview(40))

    render(
      <MemoryRouter>
        <ReportsExportsPage />
      </MemoryRouter>,
    )

    expect(screen.getByText('Loading report preview...')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('SKU-1')).toBeInTheDocument()
    })
    expect(screen.getByText('Page 1 of 2 (40 total)')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Report Type'), { target: { value: 'sales' } })
    await waitFor(() => {
      expect(reportsApi.previewReport).toHaveBeenLastCalledWith(
        expect.objectContaining({ report_type: 'sales', offset: 0 }),
        'store_manager',
        expect.any(AbortSignal),
      )
    })

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(reportsApi.previewReport).toHaveBeenLastCalledWith(
        expect.objectContaining({ offset: 25, limit: 25 }),
        'store_manager',
        expect.any(AbortSignal),
      )
    })
  })

  it('handles empty state and 403 workspace permission error', async () => {
    vi.mocked(reportsApi.previewReport)
      .mockResolvedValueOnce({
        report_type: 'inventory',
        columns: ['stock_code'],
        items: [],
        total: 0,
        limit: 25,
        offset: 0,
      })
      .mockRejectedValueOnce(new ApiError(403, 'Forbidden'))

    render(
      <MemoryRouter>
        <ReportsExportsPage />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('No matching rows')).toBeInTheDocument()
    })

    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'finance_staff' })
    fireEvent.change(screen.getByLabelText('Report Type'), { target: { value: 'audit' } })

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Access denied \(403\)/i)
    })
  })

  it('triggers CSV/JSON exports and window.print()', async () => {
    vi.mocked(reportsApi.previewReport).mockResolvedValue(makePreview(2))
    vi.mocked(reportsApi.exportReport)
      .mockResolvedValueOnce({
        blob: new Blob(['stock_code\nSKU-1\n'], { type: 'text/csv' }),
        filename: 'nexora_inventory_report.csv',
      })
      .mockResolvedValueOnce({
        blob: new Blob(['{"items":[]}'], { type: 'application/json' }),
        filename: 'nexora_inventory_report.json',
      })
    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => {})

    render(
      <MemoryRouter>
        <ReportsExportsPage />
      </MemoryRouter>,
    )

    await waitFor(() => expect(screen.getByText('SKU-1')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /Export CSV/i }))
    await waitFor(() => {
      expect(screen.getByText('Exported nexora_inventory_report.csv.')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Export JSON/i }))
    await waitFor(() => {
      expect(screen.getByText('Exported nexora_inventory_report.json.')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Print Report/i }))
    expect(printSpy).toHaveBeenCalledTimes(1)
  })
})
