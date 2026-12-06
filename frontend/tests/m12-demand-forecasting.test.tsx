import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { DemandForecastingView } from '@/features/M12-DemandForecasting/views/DemandForecastingView'
import * as forecastApi from '@/features/M12-DemandForecasting/services/forecastApi'
import type { B2BAggregateResponse } from '@/features/M12-DemandForecasting/types'
import { ApiError } from '@/services/api/client'

vi.mock('@/contexts/WorkspaceContext', () => ({
  useWorkspace: () => ({ activeWorkspace: 'store_manager' }),
}))

vi.mock('@/features/M12-DemandForecasting/components/ForecastHorizonChart', () => ({
  ForecastHorizonChart: ({ stockCode }: { stockCode: string }) => (
    <div data-testid="forecast-chart">Chart for {stockCode}</div>
  ),
}))

vi.mock('@/features/M12-DemandForecasting/components/ModelMetricsPanel', () => ({
  ModelMetricsPanel: () => <div data-testid="model-metrics-panel" />,
}))

vi.mock('@/features/M12-DemandForecasting/services/forecastApi', async () => {
  const actual = await vi.importActual<typeof import('@/features/M12-DemandForecasting/services/forecastApi')>(
    '@/features/M12-DemandForecasting/services/forecastApi'
  )
  return {
    ...actual,
    fetchSupportedHorizons: vi.fn(),
    fetchModelMetrics: vi.fn(),
    fetchModelInfo: vi.fn(),
    fetchCatalogSkus: vi.fn(),
    fetchSkuForecast: vi.fn(),
    postForecast: vi.fn(),
    postForecastPredict: vi.fn(),
    postOperationalPredict: vi.fn(),
    postB2BAggregate: vi.fn(),
    fetchForecastHistory: vi.fn(),
    fetchDemandQuarantine: vi.fn(),
    postDriftCheck: vi.fn(),
  }
})

describe('M12 Demand Forecasting Stage 2B Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(forecastApi.fetchSupportedHorizons).mockResolvedValue({
      supported_horizons_days: [7, 15, 30, 90],
      description: 'Horizons',
      horizon_definitions: {},
    })
    vi.mocked(forecastApi.fetchModelMetrics).mockResolvedValue({})
    vi.mocked(forecastApi.fetchModelInfo).mockResolvedValue({})
    vi.mocked(forecastApi.fetchCatalogSkus).mockResolvedValue({
      items: [
        {
          stock_code: 'OP-SKU-1',
          product_id: 7,
          description: 'Operational B2B SKU',
          is_uci_baseline: false,
          is_active: true,
          source: 'm01_catalog',
        },
      ],
      total: 1,
      metadata: {},
    })
    vi.mocked(forecastApi.fetchDemandQuarantine).mockResolvedValue({
      items: [],
      total: 0,
      limit: 10,
      offset: 0,
    })
  })

  it('triggers B2B aggregation, prevents duplicate submissions, and renders results', async () => {
    let resolveAgg: (val: B2BAggregateResponse) => void = () => {}
    vi.mocked(forecastApi.postB2BAggregate).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveAgg = resolve as (val: B2BAggregateResponse) => void
        })
    )

    render(<DemandForecastingView />)
    const aggButton = screen.getByRole('button', { name: 'Aggregate B2B Demand' })
    fireEvent.click(aggButton)

    expect(screen.getByRole('button', { name: 'Aggregating...' })).toBeDisabled()
    expect(forecastApi.postB2BAggregate).toHaveBeenCalledTimes(1)

    resolveAgg({
      observations_upserted: 12,
      quarantined_count: 2,
      adjustments_applied: 3,
      bulk_tender_orders_isolated: 1,
      censored_days_marked: 4,
    })

    await waitFor(() => {
      expect(screen.getByText('Observations Processed')).toBeInTheDocument()
      expect(screen.getByText('12')).toBeInTheDocument()
      expect(screen.getByText('Adjustments Applied')).toBeInTheDocument()
      expect(screen.getByText('3')).toBeInTheDocument()
      expect(screen.getByText('Quarantined Records')).toBeInTheDocument()
      expect(screen.getByText('2')).toBeInTheDocument()
    })
  })

  it('distinguishes operational B2B forecast source and insufficient_history state', async () => {
    vi.mocked(forecastApi.postOperationalPredict).mockResolvedValue({
      sku_id: 'OP-SKU-1',
      product_id: 7,
      stock_code: 'OP-SKU-1',
      description: 'Operational B2B SKU',
      is_uci_baseline: false,
      horizons: [7, 15, 30, 90],
      predictions: { '7': 14, '15': 30, '30': 60, '90': 180 },
      forecast_details: [
        { horizon_days: 7, predicted_demand: 14, model_name: 'operational_fallback_v1' },
      ],
      model_version: 'operational_fallback_v1',
      model_generation: 'production',
      source: 'operational_fallback',
      persisted_to_db: true,
      persisted_runs: [
        {
          id: 1,
          product_id: 7,
          model_run_id: 2,
          forecast_date: '2026-12-06',
          horizon_days: 7,
          predicted_quantity: 14,
          status_flag: 'insufficient_history',
          selected_workspace: 'store_manager',
          action_source: 'UI',
          created_at: '2026-12-06T10:00:00Z',
        },
      ],
      generated_at: '2026-12-06T10:00:00Z',
    })

    render(<DemandForecastingView />)

    fireEvent.click(screen.getByRole('button', { name: 'Operational B2B (POST /operational/predict)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Generate Forecast' }))

    await waitFor(() => {
      expect(screen.getByText('Operational B2B Fallback (M01)')).toBeInTheDocument()
      expect(screen.getByText('M01 Operational Scope')).toBeInTheDocument()
      expect(screen.getByText('Status: insufficient_history')).toBeInTheDocument()
      expect(
        screen.getByText(/Insufficient operational demand history \(< 29 days of B2B observations\)/i)
      ).toBeInTheDocument()
    })
  })

  it('supports forecast history pagination and empty state', async () => {
    vi.mocked(forecastApi.fetchForecastHistory)
      .mockResolvedValueOnce({
        product_id: 7,
        stock_code: 'OP-SKU-1',
        items: [
          {
            id: 11,
            product_id: 7,
            stock_code: 'OP-SKU-1',
            model_run_id: 3,
            model_name: 'NEXORA_D_30',
            model_version: 'b2b_retrain_v1',
            drift_status: 'healthy',
            evaluation_metrics: { mae: 1.2 },
            forecast_date: '2026-12-06',
            horizon_days: 30,
            predicted_quantity: 45,
            status_flag: 'ok',
            selected_workspace: 'store_manager',
            created_at: '2026-12-06T09:00:00Z',
          },
        ],
        total: 12,
        limit: 10,
        offset: 0,
      })
      .mockResolvedValueOnce({
        product_id: 7,
        stock_code: 'OP-SKU-1',
        items: [],
        total: 0,
        limit: 10,
        offset: 10,
      })

    render(<DemandForecastingView />)

    fireEvent.change(screen.getByLabelText('M01 Product ID'), { target: { value: '7' } })
    fireEvent.click(screen.getByRole('button', { name: 'Load Forecast History' }))

    await waitFor(() => {
      expect(screen.getByText('b2b_retrain_v1')).toBeInTheDocument()
      expect(screen.getByText('healthy')).toBeInTheDocument()
    })

    const nextButtons = screen.getAllByRole('button', { name: 'Next' })
    fireEvent.click(nextButtons[0])

    await waitFor(() => {
      expect(forecastApi.fetchForecastHistory).toHaveBeenLastCalledWith(7, 10, 10, 'store_manager')
      expect(
        screen.getByText('No persisted forecast history found for product #7.')
      ).toBeInTheDocument()
    })
  })

  it('renders demand quarantine list and handles empty & API error states', async () => {
    vi.mocked(forecastApi.fetchDemandQuarantine)
      .mockResolvedValueOnce({
        items: [
          {
            id: 5,
            source_type: 'b2b_order_item',
            source_reference: 'ORD-100-1',
            product_id: null,
            stock_code: 'BAD-SKU',
            failure_code: 'MISSING_UOM_CONVERSION',
            failure_reason: 'No frozen UoM conversion for BOX',
            quarantine_status: 'open',
            raw_payload: { quantity: 10, uom: 'BOX' },
            selected_workspace: 'store_manager',
            quarantined_at: '2026-12-06T08:30:00Z',
            resolved_at: null,
          },
        ],
        total: 1,
        limit: 10,
        offset: 0,
      })
      .mockRejectedValueOnce(new ApiError(500, 'Quarantine query failed', 'Database timeout'))

    render(<DemandForecastingView />)

    await waitFor(() => {
      expect(screen.getByText('MISSING_UOM_CONVERSION')).toBeInTheDocument()
      expect(screen.getByText('No frozen UoM conversion for BOX')).toBeInTheDocument()
      expect(screen.getByText('10 (BOX)')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))

    await waitFor(() => {
      expect(screen.getByText('Database timeout')).toBeInTheDocument()
    })
  })

  it('renders drift status including not_evaluated explanation and handles drift check errors', async () => {
    vi.mocked(forecastApi.postDriftCheck)
      .mockResolvedValueOnce({
        model_run_id: 9,
        horizon_days: 30,
        model_version: 'b2b_drift_check_30d',
        drift_status: 'not_evaluated',
        is_active: true,
        evaluation_metrics: { status: 'metadata_checked' },
        drift_metrics: { matched_days: 2 },
      })
      .mockRejectedValueOnce(new ApiError(409, 'Conflict', 'Retraining lock already held'))

    render(<DemandForecastingView />)

    fireEvent.click(screen.getByRole('button', { name: 'Run Drift & ModelRun Check' }))

    await waitFor(() => {
      expect(screen.getByText('Drift: not_evaluated')).toBeInTheDocument()
      expect(
        screen.getByText(/Insufficient operational observations \(< 5 matched days\) to evaluate drift/i)
      ).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Run Drift & ModelRun Check' }))

    await waitFor(() => {
      expect(screen.getByText('Retraining lock already held')).toBeInTheDocument()
    })
  })
})
