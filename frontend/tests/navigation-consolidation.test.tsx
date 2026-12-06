import { describe, it, expect, beforeEach, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppRouter } from '@/app/router/AppRouter'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import type { WorkspaceId } from '@/types/workspace'
import { CONSOLIDATED_TABS, CORE_MODULES } from '@/utils/modules'

function renderAt(initialRoute: string, workspace: WorkspaceId = 'store_manager') {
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

describe('NEXORA Five-Group / Eleven-Tab Navigation Consolidation', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'healthy', items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )
  })

  it('registers exactly 11 consolidated tabs across 5 groups and shows all 5 groups for Store Manager', () => {
    expect(CONSOLIDATED_TABS).toHaveLength(11)

    renderAt('/dashboard', 'store_manager')
    const sidebar = screen.getByLabelText('Sidebar navigation')

    expect(within(sidebar).getByText('Navigation (11)')).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /Retail Foundation/i })).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /Business Intelligence/i })).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /Inventory & Procurement/i })).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /AI & Predictive Intelligence/i })).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /Business Operations/i })).toBeInTheDocument()
  })

  it('expands and collapses groups without navigating and opens consolidated tabs', () => {
    renderAt('/dashboard', 'store_manager')
    const sidebar = screen.getByLabelText('Sidebar navigation')

    const retailBtn = within(sidebar).getByRole('button', { name: /Retail Foundation/i })
    expect(retailBtn).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(retailBtn)
    expect(retailBtn).toHaveAttribute('aria-expanded', 'true')
    const catalogLink = within(sidebar).getByRole('link', { name: /Catalog & Suppliers/i })
    expect(catalogLink).toBeInTheDocument()

    fireEvent.click(catalogLink)
    expect(screen.getByRole('heading', { name: 'Catalog & Suppliers' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /M01.*Product Management/i })).toHaveAttribute('aria-selected', 'true')

    fireEvent.click(retailBtn)
    expect(retailBtn).toHaveAttribute('aria-expanded', 'false')
  })

  it('filters modules per workspace inside consolidated tabs and hides empty groups', () => {
    // Finance Staff: Catalog & Suppliers shows M01 only (no M02); Forecasting & Planning shows M12 only (no M14)
    const fin = renderAt('/dashboard/tab/catalog-suppliers', 'finance_staff')
    expect(screen.getByRole('heading', { name: /^M01\s+—\s+Product Management/i })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /M02/i })).not.toBeInTheDocument()
    fin.unmount()

    const finFc = renderAt('/dashboard/tab/forecasting-planning', 'finance_staff')
    expect(screen.getByRole('heading', { name: /^M12\s+—\s+Demand Forecasting/i })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /M14/i })).not.toBeInTheDocument()
    finFc.unmount()

    // Inventory Staff: Sales & Orders shows M05 only (no M03/M04); Business Insights shows M06 only (no M13)
    const inv = renderAt('/dashboard/tab/sales-orders', 'inventory_staff')
    expect(screen.getByRole('heading', { name: /^M05\s+—\s+Order Management/i })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /M03/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /M04/i })).not.toBeInTheDocument()
    inv.unmount()

    const invBi = renderAt('/dashboard/tab/business-insights', 'inventory_staff')
    expect(screen.getByRole('heading', { name: 'Business Intelligence' })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /M13/i })).not.toBeInTheDocument()
    invBi.unmount()

    // Purchase Manager: Group 5 (M16, M17, M18) has 0 accessible modules -> entire group hidden
    const pm = renderAt('/dashboard', 'purchase_manager')
    const sidebar = screen.getByLabelText('Sidebar navigation')
    expect(within(sidebar).queryByRole('button', { name: /Business Operations/i })).not.toBeInTheDocument()
    expect(within(sidebar).getByText('Navigation (7)')).toBeInTheDocument()
    pm.unmount()
  })

  it('exposes M02 in both Catalog & Suppliers and Procurement & Planning without duplication', () => {
    const first = renderAt('/dashboard/tab/catalog-suppliers?module=M02', 'purchase_manager')
    expect(screen.getByRole('heading', { name: /^M02\s+—\s+Supplier Management/i })).toBeInTheDocument()
    first.unmount()

    renderAt('/dashboard/tab/procurement-planning?module=M02', 'purchase_manager')
    expect(screen.getByRole('heading', { name: /^M02\s+—\s+Supplier Management/i })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: /M11.*Purchase Planning Simulator/i }))
    expect(screen.getByRole('heading', { name: /^M11\s+—\s+Purchase Planning & Procurement/i })).toBeInTheDocument()
  })

  it('keeps M07, M13, M15, M16, M17, and M18 accessible as implemented views in authorized workspaces and preserves legacy /dashboard/M01..M18 routes', () => {
    const implementedModules = [
      { tab: 'seasonality-lifecycle', id: 'M07' },
      { tab: 'business-insights', id: 'M13' },
      { tab: 'anomaly-detection', id: 'M15' },
      { tab: 'returns', id: 'M16' },
      { tab: 'finance', id: 'M17' },
      { tab: 'shipping-delivery', id: 'M18' },
    ]
    for (const mod of implementedModules) {
      const view = renderAt(`/dashboard/tab/${mod.tab}?module=${mod.id}`, 'store_manager')
      expect(
        screen.queryByText(`Module implementation will be provided by the ${mod.id} development team.`)
      ).not.toBeInTheDocument()
      expect(screen.getAllByText(new RegExp(mod.id, 'i')).length).toBeGreaterThan(0)
      view.unmount()
    }

    for (const mod of CORE_MODULES) {
      const legacy = renderAt(`/dashboard/${mod.id}`, 'store_manager')
      if (mod.id === 'M06') {
        expect(screen.getByRole('heading', { name: 'Business Intelligence' })).toBeInTheDocument()
      } else if (mod.id === 'M08') {
        expect(screen.getByRole('heading', { name: 'Product Lifecycle Intelligence' })).toBeInTheDocument()
      } else if (mod.id === 'M09') {
        expect(screen.getByRole('heading', { name: 'Inventory Control' })).toBeInTheDocument()
      } else if (mod.id === 'M10') {
        expect(screen.getByRole('heading', { name: 'Stock Movement Tracking' })).toBeInTheDocument()
      } else if (mod.id === 'M11') {
        expect(screen.getByRole('heading', { name: /^M11\s+—\s+Purchase Planning & Procurement/i })).toBeInTheDocument()
      } else {
        expect(
          screen.getByRole('heading', { name: new RegExp(`^${mod.id}\\s+—\\s+${mod.name}`) })
        ).toBeInTheDocument()
      }
      legacy.unmount()
    }
  })

  it('preserves 5 KPI cards and 11 consolidated workflow cards on WorkspaceDashboard and handles invalid tab IDs safely', () => {
    const dash = renderAt('/dashboard', 'store_manager')
    expect(screen.getByText('11 workflows available in this workspace')).toBeInTheDocument()
    expect(screen.getByText('Products')).toBeInTheDocument()
    expect(screen.getByText('Suppliers')).toBeInTheDocument()
    expect(screen.getByText('Customers')).toBeInTheDocument()
    expect(screen.getByText('Orders')).toBeInTheDocument()
    expect(screen.getByText('Net Sales (INR)')).toBeInTheDocument()
    expect(screen.getByText('Catalog & Suppliers')).toBeInTheDocument()
    expect(screen.getByText('Shipping & Delivery')).toBeInTheDocument()
    dash.unmount()

    renderAt('/dashboard/tab/nonexistent-tab', 'store_manager')
    expect(screen.getByText('11 workflows available in this workspace')).toBeInTheDocument()
  })
})
