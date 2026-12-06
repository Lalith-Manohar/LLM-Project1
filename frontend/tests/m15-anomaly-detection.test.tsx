import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { M15Page } from '@/features/M15-AnomalyDetection/M15Page'
import { ApiError } from '@/services/api/client'
import { m15Api } from '@/services/m15Api'
import type { AnomalyConfig, AnomalyScanResponse, PaginatedAnomalyResponse } from '@/types/m15'

const mockUseWorkspace = vi.fn()

vi.mock('@/contexts/WorkspaceContext', () => ({
  useWorkspace: () => mockUseWorkspace(),
}))

vi.mock('@/services/m15Api', () => ({
  m15Api: {
    listAnomalies: vi.fn(),
    runScan: vi.fn(),
    getConfig: vi.fn(),
    updateConfig: vi.fn(),
    resetConfig: vi.fn(),
  },
}))

const DEFAULT_CFG: AnomalyConfig = {
  anomaly_rolling_window_days: 30,
  anomaly_min_sample_days: 5,
  anomaly_z_threshold: '2.50',
  anomaly_price_variance_pct: '20.00',
  anomaly_return_surge_ratio: '2.00',
  anomaly_cancel_surge_ratio: '2.00',
  anomaly_depletion_ratio: '0.75',
}

function makeHistory(total = 2): PaginatedAnomalyResponse {
  return {
    items: [
      {
        id: 1,
        product_id: 10,
        stock_code: 'SKU-10',
        description: 'Widget Ten',
        reference_type: 'purchase_order',
        reference_id: 5,
        anomaly_type: 'procurement_variance',
        detection_method: 'deterministic_rule',
        severity: 'CRITICAL',
        detection_date: '2026-05-11',
        observed_value: '150.0000',
        expected_baseline: '100.0000',
        deviation_score: '50.0000',
        is_censored_context: false,
        details: { po_number: 'PO-1', variance_pct: '50.0000' },
        applied_thresholds_snapshot: DEFAULT_CFG as unknown as Record<string, unknown>,
        action_source: 'API',
        detected_at: '2026-05-11T10:00:00',
      },
      {
        id: 2,
        product_id: null,
        stock_code: null,
        description: null,
        reference_type: 'store_cancellations',
        reference_id: null,
        anomaly_type: 'cancellation_surge',
        detection_method: 'deterministic_rule',
        severity: 'HIGH',
        detection_date: '2026-05-11',
        observed_value: '4.0000',
        expected_baseline: '1.0000',
        deviation_score: '4.0000',
        is_censored_context: false,
        details: { scope: 'store_wide' },
        applied_thresholds_snapshot: DEFAULT_CFG as unknown as Record<string, unknown>,
        action_source: 'API',
        detected_at: '2026-05-11T10:00:00',
      },
    ],
    total,
    limit: 10,
    offset: 0,
    severity_counts: { CRITICAL: 1, HIGH: 1 },
    type_counts: { procurement_variance: 1, cancellation_surge: 1 },
  }
}

describe('M15Page — Anomaly Detection', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'store_manager' })
    vi.mocked(m15Api.getConfig).mockResolvedValue(DEFAULT_CFG)
  })

  it('renders loading, populated KPIs, severity counts, expandable details, and pagination', async () => {
    vi.mocked(m15Api.listAnomalies).mockResolvedValue(makeHistory(15))

    render(<M15Page />)
    expect(screen.getByRole('status')).toHaveTextContent(/Loading anomaly history/i)

    await waitFor(() => {
      expect(screen.getByText('SKU-10')).toBeInTheDocument()
    })

    expect(screen.getByText('Store-Wide')).toBeInTheDocument()
    expect(screen.getByText('Page 1 of 2 (15 total)')).toBeInTheDocument()

    // Expand JSON details
    fireEvent.click(screen.getAllByRole('button', { name: /View/i })[0])
    expect(screen.getByText(/"po_number": "PO-1"/)).toBeInTheDocument()

    // Pagination Next
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(m15Api.listAnomalies).toHaveBeenLastCalledWith(
        expect.objectContaining({ offset: 10, limit: 10 }),
        expect.any(AbortSignal),
      )
    })
  })

  it('handles empty state, API error, and date validation', async () => {
    vi.mocked(m15Api.listAnomalies).mockResolvedValueOnce({
      items: [],
      total: 0,
      limit: 10,
      offset: 0,
      severity_counts: {},
      type_counts: {},
    })

    render(<M15Page />)
    await waitFor(() => {
      expect(screen.getByText('No anomaly events match the current filters.')).toBeInTheDocument()
    })

    // Invalid date range
    fireEvent.change(screen.getByLabelText('Start Date'), { target: { value: '2026-05-20' } })
    fireEvent.change(screen.getByLabelText('End Date'), { target: { value: '2026-05-10' } })
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Start date cannot be greater than end date.',
      )
    })

    // API error
    vi.mocked(m15Api.listAnomalies).mockRejectedValueOnce(new Error('Server offline'))
    fireEvent.click(screen.getByRole('button', { name: 'Reset Filters' }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Failed to load anomaly history.')
    })
  })

  it('triggers manual scan and refreshes history', async () => {
    vi.mocked(m15Api.listAnomalies).mockResolvedValue(makeHistory(2))
    const scanRes: AnomalyScanResponse = {
      scan_date: '2026-05-11',
      detected_count: 2,
      created_count: 1,
      deduplicated_count: 1,
      alerts_created_count: 1,
      alerts_suppressed_count: 1,
      applied_config: DEFAULT_CFG,
      events: [],
    }
    vi.mocked(m15Api.runScan).mockResolvedValue(scanRes)

    render(<M15Page />)
    await waitFor(() => expect(screen.getByText('SKU-10')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /Run Anomaly Scan/i }))
    await waitFor(() => {
      expect(screen.getByTestId('m15-scan-summary')).toHaveTextContent(
        'Detected 2 · Created 1 · Deduplicated 1 · Alerts Created 1 · Alerts Suppressed 1',
      )
    })
    expect(m15Api.listAnomalies).toHaveBeenCalledTimes(2)
  })

  it('supports config update, 422 validation error, and reset confirmation for Store Manager', async () => {
    vi.mocked(m15Api.listAnomalies).mockResolvedValue(makeHistory(2))
    vi.mocked(m15Api.updateConfig)
      .mockRejectedValueOnce(new ApiError(422, 'Setting outside allowed bounds [7, 90].'))
      .mockResolvedValueOnce({ ...DEFAULT_CFG, anomaly_rolling_window_days: 14 })
    vi.mocked(m15Api.resetConfig).mockResolvedValue(DEFAULT_CFG)

    render(<M15Page />)
    await waitFor(() => expect(screen.getByLabelText('Rolling Window Days')).toBeInTheDocument())

    fireEvent.change(screen.getByLabelText('Rolling Window Days'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Configuration' }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Setting outside allowed bounds [7, 90].')
    })

    fireEvent.change(screen.getByLabelText('Rolling Window Days'), { target: { value: '14' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Configuration' }))
    await waitFor(() => {
      expect(screen.getByText(/Configuration saved/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Reset to Defaults' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Reset' }))
    await waitFor(() => {
      expect(screen.getByText('Configuration reset to system defaults.')).toBeInTheDocument()
    })
  })

  it('hides configuration controls from non-Store-Manager workspaces', async () => {
    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'finance_staff' })
    vi.mocked(m15Api.listAnomalies).mockResolvedValue(makeHistory(2))

    render(<M15Page />)
    await waitFor(() => expect(screen.getByText('SKU-10')).toBeInTheDocument())

    expect(screen.getByTestId('m15-config-restricted')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save Configuration' })).not.toBeInTheDocument()
    expect(m15Api.getConfig).not.toHaveBeenCalled()
  })
})
