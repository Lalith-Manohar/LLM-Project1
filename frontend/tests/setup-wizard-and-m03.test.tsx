import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { SetupWizardPage } from '@/features/SetupWizard/SetupWizardPage'
import { M03Page } from '@/features/M03-CustomerManagement/M03Page'

describe('Setup Wizard and M03 Customer Management', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders SetupWizardPage with show/hide password and step buttons', () => {
    render(
      <MemoryRouter>
        <SetupWizardPage />
      </MemoryRouter>
    )
    expect(screen.getByRole('heading', { name: /First-Time MySQL Setup/i })).toBeInTheDocument()
    const pwInput = screen.getByLabelText(/Password/i) as HTMLInputElement
    expect(pwInput.type).toBe('password')
    fireEvent.click(screen.getByRole('button', { name: 'Show' }))
    expect(pwInput.type).toBe('text')
    expect(screen.getByRole('button', { name: /1\. Test Connection/i })).toBeInTheDocument()
  })

  it('renders M03 Customer Management directory from API', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [
            {
              id: 1,
              uci_customer_ref: null,
              customer_name: 'Acme Retail',
              phone: '9999999999',
              email: 'acme@example.com',
              billing_address: '123 Main',
              shipping_address: null,
              city: 'Bengaluru',
              state: null,
              postal_code: '560001',
              country: 'India',
              is_active: true,
              created_at: '2026-01-01T00:00:00',
              updated_at: '2026-01-01T00:00:00',
            },
          ],
          total: 1,
          page: 1,
          page_size: 25,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )

    render(
      <WorkspaceProvider initialWorkspace="store_manager">
        <MemoryRouter>
          <M03Page />
        </MemoryRouter>
      </WorkspaceProvider>
    )

    expect(await screen.findByText('Acme Retail')).toBeInTheDocument()
  })
})
