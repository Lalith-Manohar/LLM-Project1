import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { AuditHistoryPage } from '@/system/AuditHistoryPage'
import { apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

function renderAuditPage(workspace: WorkspaceId = 'store_manager') {
  return render(
    <MemoryRouter>
      <WorkspaceProvider initialWorkspace={workspace}>
        <AuditHistoryPage />
      </WorkspaceProvider>
    </MemoryRouter>
  )
}

describe('SYS-02 Centralized History & Audit Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    window.localStorage.clear()
  })

  it('blocks non-store_manager workspaces from querying cross-module audit history', () => {
    const getSpy = vi.spyOn(apiClient, 'get')
    renderAuditPage('inventory_staff')
    expect(screen.getByText(/Store Manager \(Admin\) workspace required/i)).toBeInTheDocument()
    expect(getSpy).not.toHaveBeenCalled()
  })

  it('renders real audit logs, coverage notice, redacted detail inspection, and outbox diagnostics', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation(async (path: string) => {
      if (path.startsWith('/api/v1/history/outbox')) {
        return {
          status_counts: { pending: 1, retrying: 0, delivered: 2, dead_letter: 0 },
          items: [
            {
              id: 11,
              idempotency_key: 'tier2:M01:PRODUCT_CREATED:corr-2',
              correlation_id: 'corr-2',
              status: 'pending',
              retry_count: 0,
              max_retries: 5,
              next_retry_at: null,
              last_error: null,
              created_at: '2026-12-06T10:00:00',
              updated_at: '2026-12-06T10:00:00',
              payload: { module: 'M01', action: 'PRODUCT_CREATED', after_values: { secret: '[REDACTED]' } },
            },
          ],
          total: 1,
          limit: 25,
          offset: 0,
          manual_replay_enabled: false,
          manual_replay_notice:
            'Manual dead-letter replay is disabled until server-side authentication and authorization are implemented.',
          workspace_context: 'Store Manager (Admin)',
          correlation_id: 'corr-outbox',
        }
      }
      return {
        items: [
          {
            id: 501,
            timestamp: '2026-12-06T10:05:00',
            module: 'M09',
            action: 'STOCK_ADJUSTED',
            entity_type: 'inventory',
            entity_id: '42',
            outcome: 'SUCCESS',
            audit_tier: 'TIER_1_FAIL_CLOSED',
            action_source: 'UI',
            selected_workspace: 'store_manager',
            operator_ref: 'mgr-1',
            correlation_id: 'corr-1',
            idempotency_key: null,
            before_values: { current_quantity: '10.0000', api_key: '[REDACTED]' },
            after_values: { current_quantity: '15.0000' },
            error_summary: null,
          },
        ],
        total: 1,
        limit: 25,
        offset: 0,
        coverage_notice:
          'Records instrumented Tier 1 (fail-closed) and delivered Tier 2 (outbox) governance events. Uninstrumented actions are not captured here.',
        workspace_context: 'Store Manager (Admin)',
        correlation_id: 'corr-logs',
      }
    })

    renderAuditPage('store_manager')

    await waitFor(() => {
      expect(screen.getByText('STOCK_ADJUSTED')).toBeInTheDocument()
    })
    expect(screen.getByText(/Uninstrumented actions are not captured here/i)).toBeInTheDocument()
    expect(getSpy).toHaveBeenCalledWith(
      '/api/v1/history?limit=25&offset=0',
      expect.objectContaining({ headers: { 'X-NEXORA-Workspace': 'store_manager' } })
    )

    fireEvent.click(screen.getByRole('button', { name: 'Inspect' }))
    expect(screen.getByText(/\[REDACTED\]/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Tier 2 Outbox/i }))
    await waitFor(() => {
      expect(screen.getByText(/Pending: 1/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/Delivered: 2/i)).toBeInTheDocument()
    expect(screen.getByText(/Manual dead-letter replay is disabled/i)).toBeInTheDocument()
  })
})
