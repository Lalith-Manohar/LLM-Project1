import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { M17Page } from '@/features/M17-BillingFinance/M17Page'
import { ApiError, apiClient } from '@/services/api/client'
import type { CreditNote, Invoice, RefundRecord } from '@/features/M17-BillingFinance/types'
import type { WorkspaceId } from '@/types/workspace'

const SAMPLE_INVOICE: Invoice = {
  id: 1,
  invoice_number: 'INV-2026-000001',
  idempotency_key: null,
  order_id: 10,
  order_fulfillment_id: null,
  customer_id: 5,
  billing_snapshot: {
    customer_name: 'Acme Retail',
    billing_address: '10 MG Road',
    city: 'Bengaluru',
  },
  currency_code: 'INR',
  invoice_date: '2026-12-04',
  subtotal: '200.00',
  tax_rate: '18.00',
  tax_amount: '36.00',
  grand_total: '236.00',
  amount_paid: '100.00',
  payment_status: 'partially_paid',
  selected_workspace: 'finance_staff',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-12-04T10:00:00',
  items: [
    {
      id: 11,
      invoice_id: 1,
      order_id: 10,
      order_item_id: null,
      product_id: 101,
      description: 'Steel Bottle',
      uom_code: 'unit',
      quantity: '2.0000',
      base_uom_conversion_factor: '1.000000',
      base_uom_quantity: '2.0000',
      unit_price: '100.00',
      line_total: '200.00',
    },
  ],
}

const SAMPLE_CN: CreditNote = {
  id: 3,
  credit_note_number: 'CN-ABC12345',
  idempotency_key: null,
  invoice_id: 1,
  return_id: 7,
  currency_code: 'INR',
  amount: '50.00',
  reason: 'Returned item',
  selected_workspace: 'finance_staff',
  action_source: 'UI',
  operator_ref: null,
  created_at: '2026-12-04T11:00:00',
}

const SAMPLE_REFUND: RefundRecord = {
  id: 9,
  refund_number: 'REF-XYZ12345',
  idempotency_key: 'ref-key-1',
  payout_batch_ref: null,
  invoice_id: 1,
  credit_note_id: 3,
  currency_code: 'INR',
  amount: '50.00',
  refund_method: 'bank_transfer',
  refund_reference: null,
  refund_status: 'completed',
  notes: null,
  selected_workspace: 'finance_staff',
  action_source: 'UI',
  operator_ref: null,
  refunded_at: '2026-12-04T12:00:00',
  cancelled_at: null,
  created_at: '2026-12-04T12:00:00',
}

function renderM17(workspace: WorkspaceId = 'finance_staff') {
  return render(
    <ThemeProvider initialTheme="light">
      <WorkspaceProvider initialWorkspace={workspace}>
        <MemoryRouter>
          <M17Page />
        </MemoryRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}

function mockM17Gets() {
  return vi.spyOn(apiClient, 'get').mockImplementation((url: string) => {
    if (url.startsWith('/api/v1/customers')) {
      return Promise.resolve({ items: [{ id: 5, customer_name: 'Acme Retail', is_active: true }], total: 1 })
    }
    if (url.startsWith('/api/v1/products')) {
      return Promise.resolve({
        items: [{ id: 101, stock_code: 'FIN-101', description: 'Steel Bottle', current_unit_price: '100.00', is_active: true }],
        total: 1,
      })
    }
    if (url.startsWith('/api/v1/returns')) {
      return Promise.resolve({
        items: [
          {
            id: 7,
            return_number: 'RMA-7',
            invoice_id: 1,
            return_status: 'completed',
            currency_code: 'INR',
            total_refund_amount: '50.00',
            items: [],
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }
    if (url.startsWith('/api/v1/finance/reconciliation')) {
      return Promise.resolve({
        currency_code: 'INR',
        invoice_count: 1,
        total_invoiced: '236.00',
        total_paid: '100.00',
        total_credited: '50.00',
        total_refunded: '50.00',
        outstanding_collectible_balance: '86.00',
      })
    }
    if (url.startsWith('/api/v1/invoices/1')) {
      return Promise.resolve(SAMPLE_INVOICE)
    }
    if (url.startsWith('/api/v1/invoices')) {
      return Promise.resolve({ items: [SAMPLE_INVOICE], total: 1, page: 1, page_size: 25, total_pages: 1 })
    }
    if (url.startsWith('/api/v1/credit-notes')) {
      return Promise.resolve({ items: [SAMPLE_CN], total: 1, page: 1, page_size: 50, total_pages: 1 })
    }
    if (url.startsWith('/api/v1/refunds')) {
      return Promise.resolve({ items: [SAMPLE_REFUND], total: 1, page: 1, page_size: 50, total_pages: 1 })
    }
    if (url.startsWith('/api/v1/settings/finance')) {
      return Promise.resolve({ default_tax_rate: '18.00', currency_code: 'INR' })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
}

describe('M17 Billing & Finance Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders reconciliation KPIs, invoices, payment idempotency retry, credit notes, and refunds', async () => {
    mockM17Gets()

    let payCalls = 0
    const payKeys: string[] = []
    vi.spyOn(apiClient, 'post').mockImplementation((url: string, body: unknown) => {
      if (url === '/api/v1/invoices/1/payments') {
        payCalls += 1
        const payload = body as { idempotency_key: string }
        payKeys.push(payload.idempotency_key)
        if (payCalls === 1) {
          return Promise.reject(new ApiError(500, 'Transient payment timeout'))
        }
        return Promise.resolve({
          id: 21,
          invoice_id: 1,
          idempotency_key: payload.idempotency_key,
          payment_reference: null,
          currency_code: 'INR',
          amount: '86.00',
          payment_method: 'bank_transfer',
          payment_date: '2026-12-04',
          notes: null,
          selected_workspace: 'finance_staff',
          action_source: 'UI',
          operator_ref: null,
          created_at: '2026-12-04T12:00:00',
        })
      }
      return Promise.reject(new Error(`Unexpected POST ${url}`))
    })

    renderM17('finance_staff')

    await waitFor(() => {
      expect(screen.getByText('INV-2026-000001')).toBeInTheDocument()
      expect(screen.getByText('236.00')).toBeInTheDocument()
      expect(screen.getByText('86.00')).toBeInTheDocument()
    })

    // Open invoice detail & record payment with retry idempotency
    fireEvent.click(screen.getByRole('button', { name: /View \/ Pay/i }))
    await waitFor(() => {
      expect(screen.getByLabelText('Payment Amount')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Payment Amount'), { target: { value: '86.00' } })
    fireEvent.click(screen.getByRole('button', { name: /Record Payment/i }))
    await waitFor(() => {
      expect(screen.getByText(/Transient payment timeout/i)).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /Record Payment/i }))
    await waitFor(() => {
      expect(screen.getByText(/Payment INR 86.00 recorded/i)).toBeInTheDocument()
    })
    expect(payKeys).toHaveLength(2)
    expect(payKeys[0]).toBeTruthy()
    expect(payKeys[0]).toBe(payKeys[1])

    // Close modal & switch to Credit Notes and Refunds tabs
    fireEvent.click(screen.getByRole('button', { name: /Credit Notes \(1\)/i }))
    await waitFor(() => {
      expect(screen.getByText('CN-ABC12345')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /Refunds \(1\)/i }))
    await waitFor(() => {
      expect(screen.getByText('REF-XYZ12345')).toBeInTheDocument()
    })

    // Tax settings read-only for finance_staff
    fireEvent.click(screen.getByRole('button', { name: /Tax Settings/i }))
    await waitFor(() => {
      expect(screen.getByText(/Read-only view/i)).toBeInTheDocument()
      expect(screen.getByLabelText('Default Tax Rate')).toBeDisabled()
    })
  })

  it('allows store_manager to update tax settings and restricts unauthorized workspaces', async () => {
    const { unmount } = renderM17('inventory_staff')
    await waitFor(() => {
      expect(screen.getByText(/Access restricted/i)).toBeInTheDocument()
    })
    unmount()

    mockM17Gets()
    const putSpy = vi.spyOn(apiClient, 'put').mockResolvedValue({
      default_tax_rate: '12.00',
      currency_code: 'INR',
    })

    renderM17('store_manager')
    await waitFor(() => {
      expect(screen.getByText('INV-2026-000001')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /Tax Settings/i }))
    await waitFor(() => {
      expect(screen.getByLabelText('Default Tax Rate')).not.toBeDisabled()
    })
    fireEvent.change(screen.getByLabelText('Default Tax Rate'), { target: { value: '12.00' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Tax Rate/i }))

    await waitFor(() => {
      expect(putSpy).toHaveBeenCalledWith(
        '/api/v1/settings/finance',
        expect.objectContaining({ default_tax_rate: '12.00' }),
        expect.anything()
      )
      expect(screen.getByText(/Default tax rate updated/i)).toBeInTheDocument()
    })
  })
})
