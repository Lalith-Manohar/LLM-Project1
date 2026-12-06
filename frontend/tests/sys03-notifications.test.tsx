import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { DashboardLayout } from '@/app/layouts/DashboardLayout'
import { ApiError } from '@/services/api/client'
import { alertsApi } from '@/services/alertsApi'
import { NotificationsPage } from '@/system/NotificationsPage'
import type { PaginatedAlertResponse } from '@/types/sys03'

const mockUseWorkspace = vi.fn()

vi.mock('@/contexts/WorkspaceContext', () => ({
  useWorkspace: () => mockUseWorkspace(),
}))

vi.mock('@/contexts/ThemeContext', () => ({
  useTheme: () => ({ theme: 'light', toggleTheme: vi.fn() }),
}))

vi.mock('@/services/alertsApi', () => ({
  alertsApi: {
    listAlerts: vi.fn(),
    acknowledgeAlert: vi.fn(),
    resolveAlert: vi.fn(),
  },
}))

function makeAlertPage(total = 2, activeCount = 1): PaginatedAlertResponse {
  return {
    items: [
      {
        id: 101,
        product_id: 10,
        stock_code: 'SKU-10',
        description: 'Widget',
        anomaly_event_id: 5,
        purchase_order_id: null,
        source_module: 'anomaly_detection',
        alert_type: 'demand_spike',
        severity: 'CRITICAL',
        dedup_key: 'm15:demand_spike:10',
        title: 'Demand Spike (SKU-10)',
        message: 'Spike detected on 2026-05-11.',
        alert_status: 'active',
        created_source: 'SYSTEM',
        acknowledged_workspace: null,
        acknowledged_operator_ref: null,
        resolved_workspace: null,
        resolved_operator_ref: null,
        acknowledged_at: null,
        resolved_at: null,
        created_at: '2026-05-11T10:00:00',
      },
      {
        id: 102,
        product_id: null,
        stock_code: null,
        description: null,
        anomaly_event_id: null,
        purchase_order_id: 9,
        source_module: 'procurement',
        alert_type: 'po_overdue',
        severity: 'WARNING',
        dedup_key: 'po:9',
        title: 'PO Overdue',
        message: 'PO-9 is overdue.',
        alert_status: 'acknowledged',
        created_source: 'SYSTEM',
        acknowledged_workspace: 'purchase_manager',
        acknowledged_operator_ref: 'pm-1',
        resolved_workspace: null,
        resolved_operator_ref: null,
        acknowledged_at: '2026-05-11T11:00:00',
        resolved_at: null,
        created_at: '2026-05-11T09:00:00',
      },
    ],
    total,
    active_count: activeCount,
    limit: 10,
    offset: 0,
    severity_counts: { CRITICAL: 1, WARNING: 1 },
  }
}

describe('SYS-03 Smart Alerts Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'store_manager' })
  })

  it('renders loading, populated alerts, filters, and pagination', async () => {
    vi.mocked(alertsApi.listAlerts).mockResolvedValue(makeAlertPage(15, 1))

    render(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>,
    )

    expect(screen.getByText('Loading alerts...')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('Demand Spike (SKU-10)')).toBeInTheDocument()
    })

    expect(screen.getByText('1 Active')).toBeInTheDocument()
    expect(screen.getByText('Page 1 of 2 (15 total)')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Severity'), { target: { value: 'CRITICAL' } })
    await waitFor(() => {
      expect(alertsApi.listAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ severity: 'CRITICAL', offset: 0 }),
        'store_manager',
        expect.any(AbortSignal),
      )
    })

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(alertsApi.listAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ offset: 10, limit: 10 }),
        'store_manager',
        expect.any(AbortSignal),
      )
    })
  })

  it('renders empty state and handles 403 / 409 mutation errors', async () => {
    vi.mocked(alertsApi.listAlerts)
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        active_count: 0,
        limit: 10,
        offset: 0,
        severity_counts: {},
      })
      .mockResolvedValue(makeAlertPage(2, 1))

    const { rerender } = render(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('No notifications')).toBeInTheDocument()
    })

    // Switch workspace and reload populated alerts
    mockUseWorkspace.mockReturnValue({ activeWorkspace: 'finance_staff' })
    rerender(
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('Demand Spike (SKU-10)')).toBeInTheDocument()
    })

    vi.mocked(alertsApi.acknowledgeAlert).mockRejectedValueOnce(
      new ApiError(403, 'Workspace not permitted.'),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge' }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Workspace not permitted.')
    })

    vi.mocked(alertsApi.resolveAlert).mockRejectedValueOnce(
      new ApiError(409, 'Alert already resolved.'),
    )
    fireEvent.click(screen.getAllByRole('button', { name: 'Resolve' })[0])
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Alert already resolved.')
    })
  })

  it('acknowledges and resolves alerts and updates header notification badge', async () => {
    vi.mocked(alertsApi.listAlerts).mockResolvedValue(makeAlertPage(2, 1))
    vi.mocked(alertsApi.acknowledgeAlert).mockResolvedValue({
      ...makeAlertPage(2, 1).items[0],
      alert_status: 'acknowledged',
    })
    vi.mocked(alertsApi.resolveAlert).mockResolvedValue({
      ...makeAlertPage(2, 0).items[0],
      alert_status: 'resolved',
    })

    render(
      <MemoryRouter>
        <DashboardLayout>
          <NotificationsPage />
        </DashboardLayout>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('header-alert-count')).toHaveTextContent('1')
    })

    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge' }))
    await waitFor(() => {
      expect(screen.getByText('Alert #101 acknowledged.')).toBeInTheDocument()
    })

    fireEvent.click(screen.getAllByRole('button', { name: 'Resolve' })[0])
    await waitFor(() => {
      expect(screen.getByText('Alert #101 resolved.')).toBeInTheDocument()
    })
  })
})
