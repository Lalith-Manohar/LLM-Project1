import { describe, it, expect, beforeEach, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppRouter } from '@/app/router/AppRouter'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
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
})
