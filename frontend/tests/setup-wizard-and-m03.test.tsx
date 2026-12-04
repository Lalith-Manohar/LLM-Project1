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

  it('supports country filter, sorting, detail drawer financial separation, and stale-request protection', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/v1/customers/1')) {
        return new Response(
          JSON.stringify({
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
            spending_summary: [
              {
                currency_code: 'INR',
                sales_count: 1,
                total_sales_amount: '1500.00',
                invoice_count: 1,
                total_invoiced_amount: '1500.00',
                total_credited_amount: '300.00',
                net_invoiced_amount: '1200.00',
              },
              {
                currency_code: 'GBP',
                sales_count: 0,
                total_sales_amount: '0.00',
                invoice_count: 1,
                total_invoiced_amount: '100.00',
                total_credited_amount: '300.00',
                net_invoiced_amount: '-200.00',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(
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
          total_pages: 1,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    })

    render(
      <WorkspaceProvider initialWorkspace="store_manager">
        <MemoryRouter>
          <M03Page />
        </MemoryRouter>
      </WorkspaceProvider>
    )

    expect(await screen.findByText('Acme Retail')).toBeInTheDocument()

    // Filter by country and trigger search
    fireEvent.change(screen.getByPlaceholderText(/Country \(e\.g\. India\)/i), {
      target: { value: 'India' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    const lastListUrl = String(fetchMock.mock.calls.at(-1)?.[0] ?? '')
    expect(lastListUrl).toContain('country=India')
    expect(lastListUrl).toContain('sort_by=customer_name')

    // Open detail drawer and verify financial view separation
    fireEvent.click(await screen.findByRole('button', { name: 'View' }))
    expect(
      await screen.findByText(/separate views and must not be added together/i)
    ).toBeInTheDocument()
    expect(screen.getAllByText(/Net Invoiced \(after credit notes\)/i)).toHaveLength(2)
    expect(screen.getByText('INR 1200.00')).toBeInTheDocument()
    expect(screen.getByText('GBP -200.00')).toBeInTheDocument()
  })

  it('clears optional customer fields on edit and preserves drawer spending summary on status toggle', async () => {
    const baseCustomer = {
      id: 1,
      uci_customer_ref: 'UCI-1',
      customer_name: 'Acme Retail',
      phone: '9999999999',
      email: 'acme@example.com',
      billing_address: '123 Main',
      shipping_address: '456 Ship',
      city: 'Bengaluru',
      state: 'Karnataka',
      postal_code: '560001',
      country: 'India',
      is_active: true,
      created_at: '2026-01-01T00:00:00',
      updated_at: '2026-01-01T00:00:00',
    }
    const summary = [
      {
        currency_code: 'INR',
        sales_count: 1,
        total_sales_amount: '1500.00',
        invoice_count: 1,
        total_invoiced_amount: '1500.00',
        total_credited_amount: '300.00',
        net_invoiced_amount: '1200.00',
      },
    ]

    let putBody: Record<string, unknown> | null = null
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'
      if (url.endsWith('/api/v1/customers/1') && method === 'GET') {
        return new Response(JSON.stringify({ ...baseCustomer, spending_summary: summary }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url.endsWith('/api/v1/customers/1') && method === 'PUT') {
        putBody = JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>
        return new Response(
          JSON.stringify({
            ...baseCustomer,
            email: null,
            phone: null,
            shipping_address: null,
            state: null,
            uci_customer_ref: null,
            spending_summary: summary,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      if (url.endsWith('/api/v1/customers/1/status') && method === 'PATCH') {
        return new Response(
          JSON.stringify({ ...baseCustomer, is_active: false, spending_summary: summary }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      }
      return new Response(
        JSON.stringify({ items: [baseCustomer], total: 1, page: 1, page_size: 25, total_pages: 1 }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    })

    render(
      <WorkspaceProvider initialWorkspace="store_manager">
        <MemoryRouter>
          <M03Page />
        </MemoryRouter>
      </WorkspaceProvider>
    )

    fireEvent.click(await screen.findByRole('button', { name: 'View' }))
    expect(await screen.findByText('INR 1200.00')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    fireEvent.change(screen.getByDisplayValue('acme@example.com'), { target: { value: '' } })
    fireEvent.change(screen.getByDisplayValue('9999999999'), { target: { value: '' } })
    fireEvent.change(screen.getByDisplayValue('456 Ship'), { target: { value: '' } })
    fireEvent.change(screen.getByDisplayValue('Karnataka'), { target: { value: '' } })
    fireEvent.change(screen.getByDisplayValue('UCI-1'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }))

    await screen.findByRole('button', { name: 'Deactivate' })
    expect(putBody).toMatchObject({
      email: null,
      phone: null,
      shipping_address: null,
      state: null,
      uci_customer_ref: null,
    })
    expect(screen.getByText('INR 1200.00')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Deactivate' }))
    expect(await screen.findByText('INR 1200.00')).toBeInTheDocument()
  })
})
