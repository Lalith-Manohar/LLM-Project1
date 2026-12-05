import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { M13Page } from '@/features/M13-PriceRevenue/M13Page'
import { m13Api } from '@/services/m13Api'
import type {
  PriceCorrelationResponse,
  PriceDistributionResponse,
  RevenueContributionResponse,
} from '@/types/m13'

vi.mock('@/services/m13Api', () => ({
  m13Api: {
    getPriceDistribution: vi.fn(),
    getPriceCorrelation: vi.fn(),
    getRevenueContribution: vi.fn(),
    listCategories: vi.fn(),
  },
}))

function makePopulatedResponses(
  source: 'operational' | 'uci_historical' = 'operational',
): {
  dist: PriceDistributionResponse
  corr: PriceCorrelationResponse
  rev: RevenueContributionResponse
} {
  const currency = source === 'operational' ? 'INR' : 'GBP'
  const filters = {
    source_origin: source,
    currency_code: currency as 'INR' | 'GBP',
    category_id: null,
    stock_code: null,
    start_date: null,
    end_date: null,
    min_price: null,
    max_price: null,
  }
  return {
    dist: {
      filters,
      has_data: true,
      empty_state_reason: null,
      distribution: {
        sample_count: 10,
        excluded_invalid_price_count: 1,
        min_price: '50.00',
        p25_price: '80.00',
        median_price: '100.00',
        mean_price: '105.00',
        p75_price: '130.00',
        max_price: '200.00',
      },
      price_bands: [
        {
          band_label: '50.00 - 125.00',
          band_min: '50.00',
          band_max: '125.00',
          line_count: 7,
          total_units: '35.0000',
        },
      ],
      price_history: [
        {
          observation_date: '2026-04-02',
          stock_code: 'SKU-100',
          description: 'Widget Alpha',
          realized_unit_price: '100.00',
          quantity: '10.0000',
          catalog_unit_price: '100.00',
        },
      ],
      anomaly_indicators: [
        {
          indicator_type: 'catalog_price_deviation',
          severity: 'MEDIUM',
          stock_code: 'SKU-200',
          description: 'Widget Beta',
          observation_date: '2026-04-02',
          observed_unit_price: '140.00',
          baseline_unit_price: '200.00',
          deviation_pct: '30.00',
          quantity: '2.0000',
          threshold_rule: '>25% deviation from positive catalog current_unit_price',
          m15_anomaly_type: null,
          read_only: true,
        },
      ],
      disclaimer:
        'Observational analytics only (EXCL-04): price-quantity correlation and price intelligence are descriptive and non-causal.',
    },
    corr: {
      filters,
      has_data: true,
      empty_state_reason: null,
      sample_count: 10,
      pearson_r: null,
      correlation_status: 'zero_variance',
      scatter_sample: [
        {
          stock_code: 'SKU-100',
          unit_price: '100.00',
          quantity: '10.0000',
          observation_date: '2026-04-02',
        },
      ],
      comparative_pricing: [
        {
          stock_code: 'SKU-100',
          description: 'Widget Alpha',
          catalog_unit_price: '100.00',
          avg_realized_unit_price: '100.00',
          latest_po_unit_cost: null,
          realized_vs_catalog_diff_pct: '0.00',
          realized_margin_vs_po_pct: null,
          total_units_sold: '10.0000',
          observation_count: 1,
        },
      ],
      anomaly_indicators: [],
      disclaimer: 'Observational analytics only (EXCL-04).',
    },
    rev: {
      filters,
      granularity: 'month',
      has_data: true,
      empty_state_reason: null,
      summary: {
        total_gross_revenue: '1400.00',
        total_allocated_return_deductions: '100.00',
        total_unallocated_credit_notes: '50.00',
        total_cancellation_amount: '0.00',
        total_net_revenue: '1250.00',
        sku_count: 2,
        reconciliation_note: 'Gross vs Net reconciliation note.',
      },
      sku_revenues: [
        {
          stock_code: 'SKU-100',
          description: 'Widget Alpha',
          gross_revenue: '1000.00',
          return_deduction: '100.00',
          net_revenue: '900.00',
          net_revenue_status: 'reconciled',
          units_sold: '10.0000',
          avg_realized_unit_price: '100.00',
          latest_po_unit_cost: null,
          revenue_share_pct: '71.43',
          cumulative_pareto_pct: '71.43',
        },
        {
          stock_code: 'SKU-200',
          description: 'Widget Beta',
          gross_revenue: '400.00',
          return_deduction: '0.00',
          net_revenue: null,
          net_revenue_status: 'partially_reconciled',
          units_sold: '2.0000',
          avg_realized_unit_price: '200.00',
          latest_po_unit_cost: null,
          revenue_share_pct: '28.57',
          cumulative_pareto_pct: '100.00',
        },
      ],
      revenue_trend: [
        {
          period: '2026-04',
          gross_revenue: '1400.00',
          return_amount: '150.00',
          cancellation_amount: '0.00',
          net_revenue: '1250.00',
          units_sold: '12.0000',
        },
      ],
      disclaimer: 'Observational analytics only (EXCL-04).',
    },
  }
}

describe('M13Page — Price & Revenue Intelligence', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(m13Api.listCategories).mockResolvedValue([
      { id: 1, name: 'Electronics' },
    ])
  })

  it('renders loading, populated KPIs, scatter plot, nullable PO cost, partially reconciled SKU, and EXCL-04 disclaimer', async () => {
    const { dist, corr, rev } = makePopulatedResponses('operational')
    vi.mocked(m13Api.getPriceDistribution).mockResolvedValue(dist)
    vi.mocked(m13Api.getPriceCorrelation).mockResolvedValue(corr)
    vi.mocked(m13Api.getRevenueContribution).mockResolvedValue(rev)

    render(<M13Page />)
    expect(screen.getByRole('status')).toHaveTextContent(/Loading Price & Revenue Intelligence/i)

    await waitFor(() => {
      expect(screen.getAllByText(/₹1,400\.00/).length).toBeGreaterThan(0)
    })

    expect(screen.getByTestId('m13-source-badge')).toHaveTextContent('Source: Operational (INR)')
    expect(screen.getByRole('note')).toHaveTextContent(/Observational Analytics Only \(EXCL-04\)/i)
    expect(screen.getByText('Unavailable')).toBeInTheDocument()
    expect(screen.getByText('Partially reconciled')).toBeInTheDocument()
    expect(screen.getByText('No PO')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /scatter plot/i })).toBeInTheDocument()
  })

  it('switches source to uci_historical (GBP) and updates granularity', async () => {
    const op = makePopulatedResponses('operational')
    const uci = makePopulatedResponses('uci_historical')

    vi.mocked(m13Api.getPriceDistribution).mockImplementation(async (params) =>
      params?.source_origin === 'uci_historical' ? uci.dist : op.dist,
    )
    vi.mocked(m13Api.getPriceCorrelation).mockImplementation(async (params) =>
      params?.source_origin === 'uci_historical' ? uci.corr : op.corr,
    )
    vi.mocked(m13Api.getRevenueContribution).mockImplementation(async (params) =>
      params?.source_origin === 'uci_historical' ? uci.rev : op.rev,
    )

    render(<M13Page />)
    await waitFor(() => {
      expect(screen.getByTestId('m13-source-badge')).toHaveTextContent('Operational (INR)')
    })

    fireEvent.change(screen.getByLabelText('Data Source'), {
      target: { value: 'uci_historical' },
    })

    await waitFor(() => {
      expect(screen.getByTestId('m13-source-badge')).toHaveTextContent('UCI Historical (GBP)')
      expect(screen.getAllByText(/£1,400\.00/).length).toBeGreaterThan(0)
    })

    fireEvent.click(screen.getByRole('button', { name: 'week' }))
    await waitFor(() => {
      expect(m13Api.getRevenueContribution).toHaveBeenLastCalledWith(
        expect.objectContaining({ source_origin: 'uci_historical', granularity: 'week' }),
        expect.any(AbortSignal),
      )
    })
  })

  it('renders empty state cleanly when backend has no data', async () => {
    const empty = makePopulatedResponses('operational')
    empty.dist.has_data = false
    empty.dist.empty_state_reason = 'No operational records found.'
    empty.corr.has_data = false
    empty.corr.scatter_sample = []
    empty.rev.has_data = false
    empty.rev.empty_state_reason = 'No operational revenue records found.'
    empty.rev.sku_revenues = []
    empty.rev.revenue_trend = []

    vi.mocked(m13Api.getPriceDistribution).mockResolvedValue(empty.dist)
    vi.mocked(m13Api.getPriceCorrelation).mockResolvedValue(empty.corr)
    vi.mocked(m13Api.getRevenueContribution).mockResolvedValue(empty.rev)

    render(<M13Page />)
    await waitFor(() => {
      expect(screen.getByText('No operational revenue records found.')).toBeInTheDocument()
    })
  })

  it('shows validation error when min_price > max_price and API error on failure', async () => {
    const { dist, corr, rev } = makePopulatedResponses('operational')
    vi.mocked(m13Api.getPriceDistribution).mockRejectedValueOnce(new Error('Network down'))
    vi.mocked(m13Api.getPriceCorrelation).mockResolvedValue(corr)
    vi.mocked(m13Api.getRevenueContribution).mockResolvedValue(rev)

    render(<M13Page />)
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Failed to load M13/i)
    })

    vi.mocked(m13Api.getPriceDistribution).mockResolvedValue(dist)
    fireEvent.change(screen.getByLabelText('Min Price'), { target: { value: '500' } })
    fireEvent.change(screen.getByLabelText('Max Price'), { target: { value: '100' } })

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Minimum price cannot exceed maximum price.',
      )
    })
  })
})
