// Protects cross-module contextual navigation: carrying product/order/supplier IDs and SKUs
// across RelatedModulesMenu, EntityContextBanner, and returnTo breadcrumbs.
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppRouter } from '@/app/router/AppRouter'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import {
  buildClearedContextUrl,
  buildContextualUrl,
  parseEntityContext,
  sanitizeReturnTo,
} from '@/utils/contextualNavigation'
import type { WorkspaceId } from '@/types/workspace'

function renderRoute(initialRoute: string, workspace: WorkspaceId = 'store_manager') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter initialEntries={[initialRoute]}>
          <AppRouter />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

function renderMenu(entityType: 'product' | 'supplier' | 'customer' | 'order' | 'purchase_order', id: number, workspace: WorkspaceId) {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter initialEntries={['/dashboard/tab/catalog-suppliers']}>
          <RelatedModulesMenu entityType={entityType} entityId={id} />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

describe('NEXORA Contextual Cross-Module Navigation', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
  })

  it('supports product, supplier, customer, sales-order, and purchase-order destinations filtered by workspace without unnecessary API calls', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )

    // 1. Product in finance_staff hides M02, M09, M11, M14, M07, M08
    const prodFin = renderMenu('product', 42, 'finance_staff')
    expect(fetchSpy).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: /Related Modules/i }))
    expect(screen.getByRole('menuitem', { name: /Catalog & Suppliers \(M01\)/i })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Stock Movements \(M10\)/i })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Demand Forecasting \(M12\)/i })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: /Inventory Control \(M09\)/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: /Procurement & Planning \(M11\)/i })).not.toBeInTheDocument()
    prodFin.unmount()

    // 2. Supplier in purchase_manager exposes M02 and M11
    const supPm = renderMenu('supplier', 7, 'purchase_manager')
    fireEvent.click(screen.getByRole('button', { name: /Related Modules/i }))
    expect(screen.getByRole('menuitem', { name: /Catalog & Suppliers \(M02\)/i })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Procurement & Planning \(M11\)/i })).toBeInTheDocument()
    supPm.unmount()

    // 3. Customer in store_manager exposes M05, M04, M03; hidden in inventory_staff except M05
    const custInv = renderMenu('customer', 9, 'inventory_staff')
    fireEvent.click(screen.getByRole('button', { name: /Related Modules/i }))
    expect(screen.getByRole('menuitem', { name: /Customer Orders \(M05\)/i })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: /Realized Sales \(M04\)/i })).not.toBeInTheDocument()
    custInv.unmount()

    // 4. Sales Order in store_manager exposes M05, M04, M03, M09
    const ordSm = renderMenu('order', 15, 'store_manager')
    fireEvent.click(screen.getByRole('button', { name: /Related Modules/i }))
    expect(screen.getByRole('menuitem', { name: /Inventory & Movements \(M09\)/i })).toBeInTheDocument()
    ordSm.unmount()

    // 5. Purchase Order in purchase_manager exposes M11, M02, M01, M09
    const poPm = renderMenu('purchase_order', 22, 'purchase_manager')
    fireEvent.click(screen.getByRole('button', { name: /Related Modules/i }))
    expect(screen.getByRole('menuitem', { name: /Procurement & Planning \(M11\)/i })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Catalog & Suppliers \(M01\)/i })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Inventory & Movements \(M09\)/i })).toBeInTheDocument()
    poPm.unmount()

    // Rendering menus triggered zero API calls
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('loads contextual entity details on demand, preserves context across sub-tabs, and supports return navigation', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/v1/inventory/123')) {
        return new Response(
          JSON.stringify({ product_id: 123, stock_code: 'SKU-123', available_stock: '45.00' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    renderRoute(
      '/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=123&returnTo=%2Fdashboard%2Ftab%2Fcatalog-suppliers%3Fmodule%3DM01',
      'store_manager'
    )

    expect(screen.getByText('Product #123')).toBeInTheDocument()
    expect(fetchSpy.mock.calls.some(([u]) => String(u).includes('/api/v1/inventory/123'))).toBe(false)

    // Load details on demand
    fireEvent.click(screen.getByRole('button', { name: /Load Context Details/i }))
    await waitFor(() => {
      expect(screen.getByText('SKU-123')).toBeInTheDocument()
      expect(screen.getByText(/Available: 45\.00/i)).toBeInTheDocument()
    })

    // Switch sub-tab to M10 -> Product #123 context remains preserved
    fireEvent.click(screen.getByRole('tab', { name: /M10.*Stock Movement Tracking/i }))
    expect(screen.getByText('Product #123')).toBeInTheDocument()

    // Return to previous workflow navigates back to M01
    fireEvent.click(screen.getByRole('button', { name: /Return to previous workflow/i }))
    expect(await screen.findByRole('heading', { name: /^M01\s+—\s+Product Management/i })).toBeInTheDocument()
  })

  it('handles invalid entity context safely and renders preview trigger on implemented destinations', () => {
    const inv = renderRoute('/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=abc', 'store_manager')
    expect(screen.getByText(/Invalid or incomplete entity context/i)).toBeInTheDocument()
    inv.unmount()

    renderRoute('/dashboard/tab/seasonality-lifecycle?module=M07&entityType=product&entityId=123', 'store_manager')
    expect(screen.getByText('Product #123')).toBeInTheDocument()
    expect(screen.queryByText(/Placeholder module — contextual preview API is not yet implemented/i)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Load Context Details/i })).toBeInTheDocument()
  })

  it('builds and parses sku in contextual URLs', () => {
    const url = buildContextualUrl({
      tabId: 'inventory-movements',
      moduleId: 'M09',
      entityType: 'product',
      entityId: 1012,
      sku: '10123G',
      returnTo: '/dashboard/tab/catalog-suppliers',
    })
    expect(url).toContain('sku=10123G')
    const parsed = parseEntityContext(new URLSearchParams(url.split('?')[1]))
    expect(parsed).toEqual({
      valid: true,
      entityType: 'product',
      entityId: '1012',
      sku: '10123G',
      returnTo: '/dashboard/tab/catalog-suppliers',
    })
  })

  it('prefills destination search fields and queries from product sku context across M09, M10, M14, and M08', async () => {
    const requestedUrls: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString()
      requestedUrls.push(url)
      if (url.includes('/api/v1/inventory/movements') || url.includes('/movements')) {
        return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 25, total_pages: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url.includes('/api/v1/inventory')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                product_id: 1012,
                stock_code: '10123G',
                description: 'ARMY CAMO WRAPPING TAPE',
                category_id: 1,
                category_name: 'Gifts & Seasonal',
                base_uom: 'unit',
                is_active: true,
                physical_stock: '150.0000',
                reserved_stock: '0.0000',
                available_stock: '150.0000',
                incoming_stock: '0.0000',
                projected_available_stock: '150.0000',
                minimum_stock: '10.0000',
                safety_factor: '1.20',
                stock_status: 'in_stock',
                last_stock_update: null,
                updated_at: '2026-12-06T00:00:00Z',
              },
            ],
            summary: {
              total_items: 1,
              total_physical_stock: '150.0000',
              total_reserved_stock: '0.0000',
              total_available_stock: '150.0000',
              total_incoming_stock: '0.0000',
              total_projected_available_stock: '150.0000',
            },
            total: 1,
            page: 1,
            page_size: 25,
            total_pages: 1,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (url.includes('/api/v1/planner/recommendations')) {
        return new Response(
          JSON.stringify({
            horizon_days: 30,
            summary: { total_skus: 1, critical_count: 0, elevated_count: 0, safe_count: 1, unavailable_count: 0 },
            items: [],
            total: 0,
            page: 1,
            page_size: 25,
            total_pages: 1,
            workspace_context: 'Store Manager (Admin)',
            correlation_id: 'test',
            generated_at: '2026-12-06T00:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (url.includes('/api/v1/intelligence/lifecycle/1012')) {
        return new Response(
          JSON.stringify({
            sku: {
              product_id: 1012,
              stock_code: '10123G',
              description: 'ARMY CAMO WRAPPING TAPE',
              lifecycle_stage: 'Introduction',
              rolling_velocity: 0.5,
              prior_rolling_velocity: 0.4,
              velocity_change_pct: 25,
              order_frequency_days: 5,
              days_since_last_sale: 2,
              is_dormant_stock: false,
              current_quantity: 150,
              stock_value: 1500,
              currency: 'INR',
              data_source: 'operational',
              anchor_date: '2026-12-06',
              stage_entered_at: '2026-12-06T00:00:00Z',
              last_evaluated_at: '2026-12-06T00:00:00Z',
              manual_override: false,
            },
            classification_explanation: 'Initial operational stage.',
            snapshot_count: 0,
            snapshots: [],
            workspace_context: 'Store Manager (Admin)',
            correlation_id: 'test',
            generated_at: '2026-12-06T00:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (url.includes('/api/v1/intelligence/lifecycle')) {
        return new Response(
          JSON.stringify({
            distribution: { Introduction: 1, Growth: 0, Maturity: 0, Decline: 0, Discontinued: 0 },
            dormant_stock_count: 0,
            anchor_notes: { uci_anchor: '2011-12-09', operational_anchor: 'today' },
            non_auto_discontinued_policy: 'manual',
            items: [],
            total: 0,
            page: 1,
            page_size: 15,
            total_pages: 1,
            workspace_context: 'Store Manager (Admin)',
            correlation_id: 'test',
            generated_at: '2026-12-06T00:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    // 1. M09 prefills Search SKU or Product and sends search=10123G
    const m09 = renderRoute(
      '/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=1012&sku=10123G',
      'store_manager'
    )
    expect(screen.getByDisplayValue('10123G')).toBeInTheDocument()
    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes('/api/v1/inventory') && u.includes('search=10123G'))).toBe(true)
    })
    m09.unmount()

    // 2. M10 prefills Product ID=1012 and queries product movements for 1012
    const m10 = renderRoute(
      '/dashboard/tab/inventory-movements?module=M10&entityType=product&entityId=1012&sku=10123G',
      'store_manager'
    )
    expect(screen.getByText(/Product Movement History: 10123G \(#1012\)/i)).toBeInTheDocument()
    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes('/api/v1/inventory/1012/movements'))).toBe(true)
    })
    m10.unmount()

    // 3. M14 prefills both table search and calculator SKU STOCK CODE with 10123G
    const m14 = renderRoute(
      '/dashboard/tab/forecasting-planning?module=M14&entityType=product&entityId=1012&sku=10123G',
      'store_manager'
    )
    await waitFor(() => {
      expect(screen.getAllByDisplayValue('10123G').length).toBeGreaterThanOrEqual(2)
      expect(
        requestedUrls.some((u) => u.includes('/api/v1/planner/recommendations') && u.includes('search=10123G'))
      ).toBe(true)
    })
    m14.unmount()

    // 4. M08 prefills SKU search with 10123G, passes search=10123G, and fetches detail by stock_code
    const m08 = renderRoute(
      '/dashboard/tab/seasonality-lifecycle?module=M08&entityType=product&entityId=1012&sku=10123G',
      'store_manager'
    )
    expect(screen.getByDisplayValue('10123G')).toBeInTheDocument()
    await waitFor(() => {
      expect(
        requestedUrls.some((u) => u.includes('/api/v1/intelligence/lifecycle') && u.includes('search=10123G'))
      ).toBe(true)
      expect(
        requestedUrls.some((u) => u.includes('/api/v1/intelligence/lifecycle/10123G?by=stock_code'))
      ).toBe(true)
      expect(
        requestedUrls.some((u) => /\/api\/v1\/intelligence\/lifecycle\/1012(\?|$)/.test(u))
      ).toBe(false)
    })
    m08.unmount()

    // 5. Ordinary M09 navigation without context leaves search empty
    const plainM09 = renderRoute('/dashboard/tab/inventory-movements?module=M09', 'store_manager')
    expect(screen.queryByDisplayValue('10123G')).not.toBeInTheDocument()
    plainM09.unmount()
  })

  it('prevents nested returnTo URLs and clears context back to unfiltered state', async () => {
    const cleanReturn = sanitizeReturnTo(
      '/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=1012&sku=10123G&returnTo=%2Fdashboard%2Ftab%2Fcatalog-suppliers'
    )
    expect(cleanReturn).toBe(
      '/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=1012&sku=10123G'
    )
    expect(
      buildClearedContextUrl(
        '/dashboard/tab/inventory-movements',
        new URLSearchParams('module=M09&entityType=product&entityId=1012&sku=10123G&returnTo=%2Fdashboard')
      )
    ).toBe('/dashboard/tab/inventory-movements?module=M09')

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : String(input)
      if (url.includes('/api/v1/inventory')) {
        return new Response(
          JSON.stringify({
            items: [],
            summary: {
              total_items: 0,
              total_physical_stock: '0.0000',
              total_reserved_stock: '0.0000',
              total_available_stock: '0.0000',
              total_incoming_stock: '0.0000',
              total_projected_available_stock: '0.0000',
            },
            total: 0,
            page: 1,
            page_size: 25,
            total_pages: 1,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    renderRoute(
      '/dashboard/tab/inventory-movements?module=M09&entityType=product&entityId=1012&sku=10123G&returnTo=%2Fdashboard%2Ftab%2Fcatalog-suppliers',
      'store_manager'
    )
    expect(screen.getByDisplayValue('10123G')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Clear Context/i }))
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /Clear Context/i })).not.toBeInTheDocument()
      expect(screen.queryByDisplayValue('10123G')).not.toBeInTheDocument()
    })
  })

  it('displays Unpriced (Historical) for zero-priced UCI baseline SKUs and INR price for showcase SKUs in M01', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : String(input)
      if (url.includes('/api/v1/products')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 1,
                stock_code: '10002',
                description: 'INFLATABLE POLITICAL GLOBE',
                category_id: null,
                base_uom: 'unit',
                current_unit_price: '0.00',
                currency_code: 'INR',
                lifecycle_stage: 'Introduction',
                is_uci_baseline: true,
                is_active: true,
                created_at: '2026-12-06T00:00:00Z',
                updated_at: '2026-12-06T00:00:00Z',
              },
              {
                id: 1012,
                stock_code: '10123G',
                description: 'ARMY CAMO WRAPPING TAPE',
                category_id: 3,
                base_uom: 'unit',
                current_unit_price: '119.00',
                currency_code: 'INR',
                lifecycle_stage: 'Introduction',
                is_uci_baseline: true,
                is_active: true,
                created_at: '2026-12-06T00:00:00Z',
                updated_at: '2026-12-06T00:00:00Z',
              },
            ],
            total: 2,
            page: 1,
            page_size: 20,
            total_pages: 1,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    renderRoute('/dashboard/tab/catalog-suppliers?module=M01', 'store_manager')
    await waitFor(() => {
      expect(screen.getByText('Unpriced (Historical)')).toBeInTheDocument()
      expect(screen.getByText('INR 119.00')).toBeInTheDocument()
    })
  })
})
