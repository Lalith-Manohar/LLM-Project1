import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  CreditNote,
  CreditNoteCreatePayload,
  FinanceReconciliationResponse,
  FinanceSettings,
  FinanceSettingsUpdatePayload,
  Invoice,
  InvoiceCreatePayload,
  InvoiceListParams,
  PaginatedCreditNoteResponse,
  PaginatedInvoiceResponse,
  PaginatedRefundResponse,
  PaymentCreatePayload,
  PaymentRecord,
  RefundCreatePayload,
  RefundRecord,
} from '../types'

export function formatM17ApiError(err: unknown): {
  status: number | null
  message: string
} {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) {
      return { status: err.status, message: err.detail }
    }
    if (Array.isArray(err.detail)) {
      const joined = err.detail
        .map((item) => {
          const d = item as { loc?: unknown[]; msg?: string }
          const field = Array.isArray(d.loc) ? d.loc.join('.') : 'Field'
          return `${field}: ${d.msg ?? 'Validation error'}`
        })
        .join('; ')
      return { status: err.status, message: joined || 'Validation error.' }
    }
    return { status: err.status, message: err.message || 'M17 Finance API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M17 API.',
  }
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== '') {
      search.set(key, String(val))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function listInvoices(
  params: InvoiceListParams,
  workspace: WorkspaceId
): Promise<PaginatedInvoiceResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    customer_id: params.customer_id,
    payment_status: params.payment_status,
    search: params.search?.trim() || undefined,
    date_from: params.date_from,
    date_to: params.date_to,
  })
  return apiClient.get<PaginatedInvoiceResponse>(`/api/v1/invoices${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function getInvoice(invoiceId: number, workspace: WorkspaceId): Promise<Invoice> {
  return apiClient.get<Invoice>(`/api/v1/invoices/${invoiceId}`, {
    headers: wsHeaders(workspace),
  })
}

export function createInvoice(
  payload: InvoiceCreatePayload,
  workspace: WorkspaceId
): Promise<Invoice> {
  return apiClient.post<Invoice>(
    '/api/v1/invoices',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function recordPayment(
  invoiceId: number,
  payload: PaymentCreatePayload,
  workspace: WorkspaceId
): Promise<PaymentRecord> {
  return apiClient.post<PaymentRecord>(
    `/api/v1/invoices/${invoiceId}/payments`,
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function listCreditNotes(
  params: { page?: number; page_size?: number; invoice_id?: number },
  workspace: WorkspaceId
): Promise<PaginatedCreditNoteResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    invoice_id: params.invoice_id,
  })
  return apiClient.get<PaginatedCreditNoteResponse>(`/api/v1/credit-notes${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function createCreditNote(
  payload: CreditNoteCreatePayload,
  workspace: WorkspaceId
): Promise<CreditNote> {
  return apiClient.post<CreditNote>(
    '/api/v1/credit-notes',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function listRefunds(
  params: { page?: number; page_size?: number; invoice_id?: number },
  workspace: WorkspaceId
): Promise<PaginatedRefundResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    invoice_id: params.invoice_id,
  })
  return apiClient.get<PaginatedRefundResponse>(`/api/v1/refunds${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function createRefund(
  payload: RefundCreatePayload,
  workspace: WorkspaceId
): Promise<RefundRecord> {
  return apiClient.post<RefundRecord>(
    '/api/v1/refunds',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}

export function getReconciliation(
  params: { date_from?: string; date_to?: string },
  workspace: WorkspaceId
): Promise<FinanceReconciliationResponse> {
  const qs = buildQuery({
    date_from: params.date_from,
    date_to: params.date_to,
  })
  return apiClient.get<FinanceReconciliationResponse>(`/api/v1/finance/reconciliation${qs}`, {
    headers: wsHeaders(workspace),
  })
}

export function getFinanceSettings(workspace: WorkspaceId): Promise<FinanceSettings> {
  return apiClient.get<FinanceSettings>('/api/v1/settings/finance', {
    headers: wsHeaders(workspace),
  })
}

export function updateFinanceSettings(
  payload: FinanceSettingsUpdatePayload,
  workspace: WorkspaceId
): Promise<FinanceSettings> {
  return apiClient.put<FinanceSettings>(
    '/api/v1/settings/finance',
    { ...payload, selected_workspace: payload.selected_workspace ?? workspace },
    { headers: wsHeaders(workspace) }
  )
}
