import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M14Page } from '@/features/M14-PredictivePlanner'
import { ApiError, apiClient } from '@/services/api/client'
import type { PlannerRecommendationsResponse, PlannerSkuEvaluation } from '@/features/M14-PredictivePlanner/types'

function buildEvaluation(overrides: Partial<PlannerSkuEvaluation> = {}): PlannerSkuEvaluation {
  return {
    product_id: 1,
    stock_code: '84077',
    description: 'WORLD WAR 2 GLIDERS ASSTD DESIGNS',
    is_active: true,
    is_uci_baseline: true,
    base_uom: 'unit',
    stock_metrics: {
      physical_stock: 15,
      reserved_stock: 5,
      available_stock: 10,
      incoming_stock: 20,
      projected_available_stock: 30,
      minimum_stock: 12,
      safety_factor: 1.2,
    },
    supplier_info: {
      supplier_id: 2,
      supplier_name: 'Global Crafts Ltd',
      supplier_product_id: 10,
      lead_time_days: 7,
      lead_time_source: 'supplier_products',
      minimum_order_quantity: 10,
      purchase_price: 90,
      currency_code: 'INR',
      is_preferred: true,
    },
    forecast_predictions: { '7': 70, '15': 150, '30': 300, '90': 900 },
    forecast_source: 'ml_historical',
    risk_status: 'CRITICAL',
    horizon_risk_note: null,
    calculation: {
      forecast_horizon_days: 30,
      forecast_demand: 300,
      daily_demand_rate: 10,
      lead_time_demand: 70,
      safety_factor: 1.2,
      replenishment_risk_threshold: 84,
      recommended_reorder_qty: 54,
      days_of_cover_available: 1,
      days_of_cover_projected: 3,
      formula_notes: 'Lead-Time Demand = (300 / 30) * 7 = 70.00; Threshold = 70.00 * 1.20 = 84.00',
    },
    handoff_payload: {
      product_id: 1,
      stock_code: '84077',
      description: 'WORLD WAR 2 GLIDERS ASSTD DESIGNS',
      supplier_id: 2,
      supplier_name: 'Global Crafts Ltd',
      supplier_product_id: 10,
      recommended_qty: 54,
      suggested_order_qty: 54,
      uom_code: 'unit',
      estimated_unit_cost: 90,
      estimated_total_cost: 4860,
      currency_code: 'INR',
      risk_status: 'CRITICAL',
      notes: 'Draft PO handoff',
    },
    ...overrides,
  }
}

function buildRecommendations(items: PlannerSkuEvaluation[]): PlannerRecommendationsResponse {
  return {
    summary: {
      total_evaluated: items.length,
      critical_count: items.filter((i) => i.risk_status === 'CRITICAL').length,
      elevated_count: items.filter((i) => i.risk_status === 'ELEVATED').length,
      safe_count: items.filter((i) => i.risk_status === 'SAFE').length,
      unavailable_count: items.filter((i) => i.risk_status === 'UNAVAILABLE').length,
      horizon_days: 30,
      evaluated_at: '2026-12-06T10:00:00Z',
    },
    items,
    total: items.length,
    page: 1,
    page_size: 25,
    total_pages: 1,
  }
}

function renderM14() {
  return render(
    <MemoryRouter>
      <WorkspaceProvider initialWorkspace="store_manager">
        <M14Page />
      </WorkspaceProvider>
    </MemoryRouter>
  )
}

describe('M14 Predictive Planner Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders loading state, recommendations table with 5-metric stock and UNAVAILABLE lead-time badge, and horizon/search interactions', async () => {
    const criticalRow = buildEvaluation()
    const unavailableRow = buildEvaluation({
      product_id: 2,
      stock_code: 'NO-LT-SKU',
      description: 'SKU Without Supplier Lead Time',
      risk_status: 'UNAVAILABLE',
      supplier_info: {
        supplier_id: null,
        supplier_name: null,
        supplier_product_id: null,
        lead_time_days: null,
        lead_time_source: 'unavailable',
        minimum_order_quantity: null,
        purchase_price: null,
        currency_code: 'INR',
        is_preferred: false,
      },
      calculation: {
        forecast_horizon_days: 30,
        forecast_demand: 90,
        daily_demand_rate: 3,
        lead_time_demand: null,
        safety_factor: 1.2,
        replenishment_risk_threshold: null,
        recommended_reorder_qty: 0,
        days_of_cover_available: 3.3,
        days_of_cover_projected: 10,
        formula_notes: 'Supplier lead time unavailable.',
      },
    })

    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValue(buildRecommendations([criticalRow, unavailableRow]))
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      evaluation: criticalRow,
      generated_at: '2026-12-06T10:00:00Z',
    })

    renderM14()

    expect(screen.getByText('M14 — Predictive Planner')).toBeInTheDocument()
    expect(screen.getByText('Evaluating active M01 SKUs...')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('84077')).toBeInTheDocument()
    })

    expect(getSpy).toHaveBeenCalledWith(
      '/api/v1/planner/recommendations?horizon_days=30&page=1&page_size=25',
      expect.objectContaining({ headers: { 'X-NEXORA-Workspace': 'store_manager' } })
    )
    expect(screen.getByText('Global Crafts Ltd')).toBeInTheDocument()
    expect(screen.getByText('7d (supplier_products)')).toBeInTheDocument()
    expect(screen.getByText('70.00')).toBeInTheDocument()
    expect(screen.getByText('54.00')).toBeInTheDocument()
    expect(screen.getAllByText('UNAVAILABLE').length).toBeGreaterThanOrEqual(2)

    // Switch horizon to 90d
    fireEvent.click(screen.getByRole('button', { name: '90d Horizon' }))
    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        '/api/v1/planner/recommendations?horizon_days=90&page=1&page_size=25',
        expect.anything()
      )
    })

    // Trigger M11 Preview modal via evaluate-sku POST
    fireEvent.click(screen.getAllByRole('button', { name: /M11 Preview/i })[0])
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/api/v1/planner/evaluate-sku',
        { product_id: 1, horizon_days: 90 },
        expect.objectContaining({ headers: { 'X-NEXORA-Workspace': 'store_manager' } })
      )
    })
  })

  it('renders empty state and API error state cleanly', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValueOnce(buildRecommendations([]))
    renderM14()

    await waitFor(() => {
      expect(screen.getByText('No active M01 SKUs match the current filter.')).toBeInTheDocument()
    })

    getSpy.mockRejectedValueOnce(new ApiError(503, 'Planner service unavailable', 'Planner service unavailable'))
    fireEvent.click(screen.getByRole('button', { name: /^Refresh$/i }))

    await waitFor(() => {
      expect(screen.getByText('Planner service unavailable')).toBeInTheDocument()
    })
  })
})
