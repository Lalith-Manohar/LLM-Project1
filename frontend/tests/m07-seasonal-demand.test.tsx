import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M07Page } from '@/features/M07-SeasonalDemand/M07Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

const DISCLAIMER =
  'Observed historical patterns only; past seasonal demand surges or weekday concentrations do not guarantee future recurrence.'

const SAMPLE_WEEKDAY_RES = {
  disclaimer: DISCLAIMER,
  sources: [
    {
      source_origin: 'uci_historical' as const,
      currency: 'GBP' as const,
      label: 'UCI Historical Dataset (2009-2011, GBP)',
      data_span: {
        start_date: '2010-01-04',
        end_date: '2010-01-10',
        record_count: 2,
        has_data: true,
        empty_state_reason: null,
      },
      total_gross_units: '30.0000',
      total_gross_revenue: '300.00',
      coverage: {
        is_sparse: true,
        observed_days: 2,
        span_days: 7,
        warning_message: 'Sparse coverage for selection: 2 active sales day(s) across 7 calendar day(s).',
      },
      weekdays: [
        {
          weekday_index: 0,
          weekday_name: 'Mon',
          gross_units: '10.0000',
          gross_revenue: '100.00',
          calendar_day_count: 1,
          zero_demand_days: 0,
          average_daily_units: '10.0000',
          average_daily_revenue: '100.00',
          share_pct: '33.33',
        },
      ],
    },
    {
      source_origin: 'operational' as const,
      currency: 'INR' as const,
      label: 'Live Operational Store (INR)',
      data_span: {
        start_date: null,
        end_date: null,
        record_count: 0,
        has_data: false,
        empty_state_reason: 'No operational sales records match the selected filters.',
      },
      total_gross_units: '0.0000',
      total_gross_revenue: '0.00',
      coverage: {
        is_sparse: true,
        observed_days: 0,
        span_days: 0,
        warning_message: 'No gross positive sales observed in the selected span.',
      },
      weekdays: [],
    },
  ],
}

const SAMPLE_HEATMAP_RES = {
  disclaimer: DISCLAIMER,
  sources: [
    {
      source_origin: 'uci_historical' as const,
      currency: 'GBP' as const,
      label: 'UCI Historical Dataset (2009-2011, GBP)',
      data_span: {
        start_date: '2011-01-01',
        end_date: '2011-12-09',
        record_count: 2,
        has_data: true,
        empty_state_reason: null,
      },
      total_gross_units: '75.0000',
      total_gross_revenue: '750.00',
      partial_months: [12],
      cells: Array.from({ length: 84 }, (_, idx) => {
        const month = Math.floor(idx / 7) + 1
        const weekday_index = idx % 7
        return {
          month,
          month_name: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][month - 1],
          weekday_index,
          weekday_name: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][weekday_index],
          gross_units: month === 12 && weekday_index === 0 ? '60.0000' : '0.0000',
          gross_revenue: '0.00',
          calendar_day_count: 1,
          average_daily_units: month === 12 && weekday_index === 0 ? '60.0000' : '0.0000',
          is_partial_month: month === 12,
        }
      }),
    },
  ],
}

const SAMPLE_MONTHLY_RES = {
  disclaimer: DISCLAIMER,
  sources: [
    {
      source_origin: 'uci_historical' as const,
      currency: 'GBP' as const,
      label: 'UCI Historical Dataset (2009-2011, GBP)',
      data_span: {
        start_date: '2011-01-01',
        end_date: '2011-12-09',
        record_count: 2,
        has_data: true,
        empty_state_reason: null,
      },
      surge_threshold: '1.25',
      overall_daily_average: '0.2187',
      coverage: { is_sparse: false, observed_days: 2, span_days: 343, warning_message: null },
      months: [
        {
          month: 12,
          month_name: 'Dec',
          gross_units: '60.0000',
          gross_revenue: '600.00',
          calendar_day_count: 9,
          average_daily_units: '6.6667',
          seasonal_index: '30.4833',
          is_surge: true,
          is_partial_month: true,
        },
      ],
      yearly_overlays: [
        {
          year: 2011,
          points: Array.from({ length: 12 }, (_, idx) => ({
            month: idx + 1,
            month_name: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][idx],
            gross_units: idx === 11 ? '60.0000' : null,
            gross_revenue: idx === 11 ? '600.00' : null,
            average_daily_units: idx === 11 ? '6.6667' : null,
            calendar_day_count: idx === 11 ? 9 : 0,
            is_available: idx === 11,
            is_partial_month: idx === 11,
          })),
        },
      ],
    },
  ],
}

const SAMPLE_COMPARE_RES = {
  disclaimer: DISCLAIMER,
  sources: [
    {
      source_origin: 'uci_historical' as const,
      currency: 'GBP' as const,
      label: 'UCI Historical Dataset (2009-2011, GBP)',
      period_a: {
        start_date: '2009-01-01',
        end_date: '2009-01-07',
        calendar_days: 7,
        gross_units: '0.0000',
        gross_revenue: '0.00',
        average_daily_units: '0.0000',
      },
      period_b: {
        start_date: '2010-01-04',
        end_date: '2010-01-10',
        calendar_days: 7,
        gross_units: '30.0000',
        gross_revenue: '300.00',
        average_daily_units: '4.2857',
      },
      units_delta: '30.0000',
      units_delta_pct: null,
      revenue_delta: '300.00',
      revenue_delta_pct: null,
      daily_velocity_delta: '4.2857',
      daily_velocity_delta_pct: null,
    },
  ],
}

function renderM07(workspace: WorkspaceId = 'store_manager') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M07Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

describe('M07 Seasonal Demand Calendar Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders separated GBP/INR weekday patterns, heatmap, monthly surges/overlays, and period comparison', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) {
        return Promise.resolve({ items: [{ id: 1, name: 'Homeware', is_active: true }], total: 1 })
      }
      if (url.startsWith('/api/v1/intelligence/seasonality/day-of-week')) {
        return Promise.resolve(SAMPLE_WEEKDAY_RES)
      }
      if (url.startsWith('/api/v1/intelligence/seasonality/heatmap')) {
        return Promise.resolve(SAMPLE_HEATMAP_RES)
      }
      if (url.startsWith('/api/v1/intelligence/seasonality/monthly')) {
        return Promise.resolve(SAMPLE_MONTHLY_RES)
      }
      if (url.startsWith('/api/v1/intelligence/seasonality/compare')) {
        return Promise.resolve(SAMPLE_COMPARE_RES)
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })

    renderM07('store_manager')

    await waitFor(() => {
      expect(screen.getByText(/UCI Historical Dataset \(2009-2011, GBP\)/i)).toBeInTheDocument()
      expect(screen.getByText(/Live Operational Store \(INR\)/i)).toBeInTheDocument()
      expect(screen.getByText(/33.33%/i)).toBeInTheDocument()
      expect(screen.getByText(/Sparse coverage/i)).toBeInTheDocument()
    })

    // Heatmap tab
    fireEvent.click(screen.getByRole('button', { name: /Monthly Heatmap/i }))
    await waitFor(() => {
      expect(screen.getByText(/Partial months: Dec/i)).toBeInTheDocument()
    })

    // Monthly surges & overlays tab
    fireEvent.click(screen.getByRole('button', { name: /Monthly Surges & Overlays/i }))
    await waitFor(() => {
      expect(screen.getByText('Surge')).toBeInTheDocument()
      expect(screen.getByText('Partial')).toBeInTheDocument()
      expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0)
    })

    // Period comparison tab
    fireEvent.click(screen.getByRole('button', { name: /Period Comparison/i }))
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/intelligence/seasonality/compare'),
        expect.anything()
      )
      expect(screen.getAllByText('N/A').length).toBe(3)
    })
  })

  it('validates invalid date ranges and displays API error state', async () => {
    vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
      if (url.startsWith('/api/v1/categories')) {
        return Promise.resolve({ items: [], total: 0 })
      }
      return Promise.reject(new ApiError(500, 'Seasonality service offline'))
    })

    renderM07('purchase_manager')
    await waitFor(() => {
      expect(screen.getByText(/Seasonality service offline/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText('Start Date'), { target: { value: '2011-06-10' } })
    fireEvent.change(screen.getByLabelText('End Date'), { target: { value: '2011-06-01' } })
    fireEvent.click(screen.getByRole('button', { name: /^Apply$/i }))

    await waitFor(() => {
      expect(screen.getByText(/Start date cannot be after end date/i)).toBeInTheDocument()
    })
  })
})
