// Protects Phase B demo-user provenance: Page 1 selector cards backed by /api/v1/demo-users
// and Store Manager-only UserManagementPage CRUD without treating workspace selection as auth.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { WorkspaceSelectionPage } from '@/pages/WorkspaceSelection/WorkspaceSelectionPage'
import { demoUsersApi, type DemoUser } from '@/services/api/demoUsers'
import { UserManagementPage } from '@/system/UserManagementPage'

vi.mock('@/services/api/demoUsers', () => ({
  demoUsersApi: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    updateStatus: vi.fn(),
    remove: vi.fn(),
  },
}))

const DEMO_USERS: DemoUser[] = [
  {
    id: 1,
    user_key: 'demo_store_manager',
    display_name: 'Store Manager (Admin)',
    access_level: 'store_manager',
    assigned_workspace: 'store_manager',
    is_active: true,
    created_at: '2026-12-06T00:00:00Z',
    updated_at: '2026-12-06T00:00:00Z',
  },
  {
    id: 2,
    user_key: 'demo_inventory_staff',
    display_name: 'Inventory Lead',
    access_level: 'inventory_staff',
    assigned_workspace: 'inventory_staff',
    is_active: true,
    created_at: '2026-12-06T00:00:00Z',
    updated_at: '2026-12-06T00:00:00Z',
  },
]

describe('Phase B Demo User Management & Preserved Selector', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
    vi.mocked(demoUsersApi.list).mockResolvedValue({ items: DEMO_USERS, total: 2 })
  })

  it('preserves Page 1 selector and navigates directly to /dashboard on user click', async () => {
    render(
      <ThemeProvider>
        <WorkspaceProvider>
          <MemoryRouter initialEntries={['/?select=1']}>
            <Routes>
              <Route path="/" element={<WorkspaceSelectionPage />} />
              <Route path="/dashboard" element={<div>Dashboard Landing</div>} />
            </Routes>
          </MemoryRouter>
        </WorkspaceProvider>
      </ThemeProvider>
    )

    expect(
      screen.getByRole('heading', { name: 'Welcome to NEXORA — Select Your Workspace' })
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('Inventory Lead')).toBeInTheDocument()
    })

    const openButtons = screen.getAllByRole('button', { name: /Open Workspace/i })
    fireEvent.click(openButtons[1])

    await waitFor(() => {
      expect(screen.getByText('Dashboard Landing')).toBeInTheDocument()
      expect(window.localStorage.getItem('nexora.workspace')).toBe('inventory_staff')
      expect(window.localStorage.getItem('nexora.demo_user')).toBe('demo_inventory_staff')
    })
  })

  it('supports listing, creating, deactivating, and removing demo users in UserManagementPage', async () => {
    vi.mocked(demoUsersApi.create).mockResolvedValue({
      id: 3,
      user_key: 'demo_buyer',
      display_name: 'Buyer One',
      access_level: 'purchase_manager',
      assigned_workspace: 'purchase_manager',
      is_active: true,
      created_at: '2026-12-06T00:00:00Z',
      updated_at: '2026-12-06T00:00:00Z',
    })
    vi.mocked(demoUsersApi.updateStatus).mockResolvedValue({ ...DEMO_USERS[1], is_active: false })
    vi.mocked(demoUsersApi.remove).mockResolvedValue(undefined)

    render(
      <WorkspaceProvider initialWorkspace="store_manager">
        <MemoryRouter>
          <UserManagementPage />
        </MemoryRouter>
      </WorkspaceProvider>
    )

    await waitFor(() => {
      expect(screen.getByText('Store Manager (Admin)')).toBeInTheDocument()
      expect(screen.getByText('Inventory Lead')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /Create User/i }))
    fireEvent.change(screen.getByPlaceholderText(/Regional Warehouse Lead/i), {
      target: { value: 'Buyer One' },
    })
    fireEvent.click(screen.getAllByRole('button', { name: 'Create User' })[1])

    await waitFor(() => {
      expect(demoUsersApi.create).toHaveBeenCalled()
    })

    const deactButtons = screen.getAllByRole('button', { name: 'Deactivate' })
    fireEvent.click(deactButtons[1])
    await waitFor(() => {
      expect(demoUsersApi.updateStatus).toHaveBeenCalledWith(2, false, 'store_manager')
    })

    const removeButtons = screen.getAllByRole('button', { name: 'Remove' })
    fireEvent.click(removeButtons[1])
    await waitFor(() => {
      expect(demoUsersApi.remove).toHaveBeenCalledWith(2, 'store_manager')
    })
  })
})
