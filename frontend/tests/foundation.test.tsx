import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppRouter } from '@/app/router/AppRouter'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ConfirmDialog,
  ErrorState,
  Input,
  Select,
  Skeleton,
  StatusBadge,
  Table,
} from '@/components/shared'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WORKSPACE_STORAGE_KEY, WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { API_BASE_URL, ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import { CORE_MODULES, SUPPORTING_CAPABILITIES, WORKSPACES } from '@/utils/modules'

function renderApp(initialRoute = '/', initialWorkspace?: WorkspaceId) {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={initialWorkspace}>
        <MemoryRouter initialEntries={[initialRoute]}>
          <AppRouter />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

describe('NEXORA Shared Frontend Skeleton', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.classList.remove('dark')
    vi.restoreAllMocks()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'healthy', service: 'backend', version: '0.1.0' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    )
  })

  it('renders Page 1 on first visit with 4 workspaces and zero password inputs', () => {
    const { container } = renderApp('/')
    expect(
      screen.getByRole('heading', { name: 'Welcome to NEXORA — Select Your Workspace' })
    ).toBeInTheDocument()

    expect(WORKSPACES).toHaveLength(4)
    expect(screen.getByText('Store Manager (Admin)')).toBeInTheDocument()
    expect(screen.getByText('Inventory Staff')).toBeInTheDocument()
    expect(screen.getByText('Purchase Manager')).toBeInTheDocument()
    expect(screen.getByText('Finance Staff')).toBeInTheDocument()
    expect(container.querySelector('input[type="password"]')).toBeNull()
  })

  it('persists selected workspace and restores it on returning visits', () => {
    const first = renderApp('/')
    const buttons = screen.getAllByRole('button', { name: /Open Workspace/i })
    fireEvent.click(buttons[2]) // Purchase Manager

    expect(window.localStorage.getItem(WORKSPACE_STORAGE_KEY)).toBe('purchase_manager')
    expect(screen.getByTestId('current-workspace-badge')).toHaveTextContent(
      'Workspace: Purchase Manager'
    )
    first.unmount()

    // Returning visit to "/" restores last-selected workspace dashboard
    renderApp('/')
    expect(screen.getByTestId('current-workspace-badge')).toHaveTextContent(
      'Workspace: Purchase Manager'
    )
    expect(screen.getByRole('heading', { name: 'Welcome to Purchase Manager' })).toBeInTheDocument()
  })

  it('defines 18 core modules and 4 supporting capabilities and enforces workspace visibility', () => {
    expect(CORE_MODULES).toHaveLength(18)
    expect(SUPPORTING_CAPABILITIES).toHaveLength(4)

    renderApp('/dashboard', 'inventory_staff')
    const sidebar = screen.getByLabelText('Sidebar navigation')

    // User Management is Store Manager only
    expect(within(sidebar).queryByText('User Management')).not.toBeInTheDocument()

    // Expand Retail Foundation group to verify M03 is hidden in Inventory Staff
    fireEvent.click(within(sidebar).getByRole('button', { name: /Retail Foundation/i }))
    expect(within(sidebar).queryByText('Customer Management')).not.toBeInTheDocument()

    // Switch to Store Manager -> User Management and all 5 groups visible
    fireEvent.change(screen.getByLabelText('Switch workspace'), {
      target: { value: 'store_manager' },
    })
    expect(within(sidebar).getByText('User Management')).toBeInTheDocument()

    // Multiple groups can remain expanded simultaneously
    fireEvent.click(within(sidebar).getByRole('button', { name: /Business Intelligence/i }))
    expect(within(sidebar).getByRole('link', { name: /Catalog & Suppliers/ })).toBeInTheDocument()
    expect(within(sidebar).getByRole('link', { name: /Business Insights/ })).toBeInTheDocument()
  })

  it('supports sidebar collapse/expand with localStorage persistence', () => {
    renderApp('/dashboard', 'store_manager')
    const sidebar = screen.getByLabelText('Sidebar navigation')
    expect(sidebar).toHaveAttribute('data-collapsed', 'false')

    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    expect(sidebar).toHaveAttribute('data-collapsed', 'true')
    expect(window.localStorage.getItem('nexora.sidebarCollapsed')).toBe('true')

    fireEvent.click(screen.getByRole('button', { name: 'Expand sidebar' }))
    expect(sidebar).toHaveAttribute('data-collapsed', 'false')
  })

  it('switches light/dark theme and persists preference', () => {
    renderApp('/dashboard', 'store_manager')
    expect(document.documentElement.classList.contains('dark')).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Toggle theme' }))
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(window.localStorage.getItem('nexora.theme')).toBe('dark')
  })

  it('routes all 18 modules with accurate status labels and placeholder pages for unfinished modules', () => {
    const completedIds = CORE_MODULES.filter((m) => m.status === 'completed').map((m) => m.id)
    const partialIds = CORE_MODULES.filter((m) => m.status === 'partial').map((m) => m.id)
    const foundationIds = CORE_MODULES.filter((m) => m.status === 'foundation').map((m) => m.id)
    const placeholderIds = CORE_MODULES.filter((m) => m.status === 'placeholder').map((m) => m.id)

    expect(completedIds).toEqual(['M01', 'M04', 'M05', 'M06', 'M07', 'M08', 'M09', 'M10', 'M11'])
    expect(partialIds).toEqual(['M02', 'M03', 'M12', 'M14', 'M18'])
    expect(foundationIds).toEqual([])
    expect(placeholderIds).toEqual(['M13', 'M15', 'M16', 'M17'])

    for (const mod of CORE_MODULES) {
      const view = renderApp(`/dashboard/${mod.id}`, 'store_manager')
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
      } else if (mod.status === 'completed' || mod.status === 'partial' || mod.id === 'M16' || mod.id === 'M17') {
        expect(
          screen.getByRole('heading', { name: new RegExp(`^${mod.id}\\s+—\\s+${mod.name}`) })
        ).toBeInTheDocument()
      } else {
        expect(
          screen.getByRole('heading', { name: `${mod.id} — ${mod.name}` })
        ).toBeInTheDocument()
        expect(
          screen.getByText(`Module implementation will be provided by the ${mod.id} development team.`)
        ).toBeInTheDocument()
      }
      view.unmount()
    }

    renderApp('/dashboard', 'store_manager')
    expect(screen.getByText('11 workflows available in this workspace')).toBeInTheDocument()
    expect(screen.getByText('Products')).toBeInTheDocument()
    expect(screen.getByText('Net Sales (INR)')).toBeInTheDocument()
    expect(screen.getAllByText(/Completed/).length).toBeGreaterThanOrEqual(8)
    expect(screen.getAllByText(/Partial/).length).toBeGreaterThanOrEqual(4)
    expect(screen.getAllByText(/Planned/).length).toBeGreaterThanOrEqual(4)
  })

  it('renders header global search, notifications panel, and User Management scaffold', () => {
    renderApp('/dashboard/user-management', 'store_manager')
    expect(screen.getByRole('heading', { name: 'User Management' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Create User' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'View User' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Edit User' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Activate / Deactivate' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Safe Deletion' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: 'Open global search' }))
    expect(screen.getByRole('dialog', { name: 'Global Search' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Close modal' }))

    fireEvent.click(screen.getByRole('button', { name: 'Open notifications' }))
    expect(screen.getByRole('region', { name: 'Notifications panel' })).toBeInTheDocument()
  })

  it('renders shared UI components and handles Fetch API errors', async () => {
    const onConfirm = vi.fn()
    render(
      <Card>
        <CardHeader>
          <CardTitle>Shared UI Smoke Test</CardTitle>
        </CardHeader>
        <CardContent>
          <Input label="SKU Code" placeholder="SKU-001" />
          <Select label="Status" options={[{ value: 'active', label: 'Active' }]} />
          <StatusBadge variant="success">Active</StatusBadge>
          <Skeleton className="h-4 w-24" />
          <ErrorState message="Load failed" />
          <Table
            columns={[{ key: 'sku', header: 'SKU', render: (r: { sku: string }) => r.sku }]}
            data={[{ sku: 'SKU-001' }]}
            getRowKey={(r) => r.sku}
          />
          <Button>Save</Button>
          <ConfirmDialog
            open
            onClose={vi.fn()}
            onConfirm={onConfirm}
            title="Confirm Action"
            message="Proceed?"
          />
        </CardContent>
      </Card>
    )
    expect(screen.getByText('Shared UI Smoke Test')).toBeInTheDocument()
    expect(screen.getByText('Load failed')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)

    expect(API_BASE_URL).toBe('http://localhost:8000')
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Product not found' }), {
        status: 404,
        headers: { 'Content-Type': 'application/json' },
      })
    )
    await expect(apiClient.get('/api/v1/products/999')).rejects.toEqual(
      expect.objectContaining<Partial<ApiError>>({
        name: 'ApiError',
        status: 404,
        message: 'Product not found',
      })
    )
  })
})
