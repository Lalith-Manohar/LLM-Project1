import { ApiError } from './api'
import {
  CustomerCreate,
  CustomerListParams,
  CustomerListResponse,
  CustomerResponse,
  CustomerStatusUpdate,
  CustomerUpdate,
} from '../types/customer'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

export class CustomerApiError extends ApiError {
  errorCode?: string

  constructor(status: number, message: string, detail?: unknown, errorCode?: string) {
    super(status, message, detail)
    this.name = 'CustomerApiError'
    this.errorCode = errorCode
  }
}

function parseApiErrorMessage(status: number, data: Record<string, unknown>): { message: string; errorCode?: string } {
  const errorCode = typeof data.error_code === 'string' ? data.error_code : undefined

  // Planned Section 9.2 error envelope
  if (typeof data.message === 'string' && data.message.trim()) {
    return { message: errorCode ? `[${errorCode}] ${data.message}` : data.message, errorCode }
  }

  // Standard FastAPI detail error
  if (typeof data.detail === 'string' && data.detail.trim()) {
    return { message: data.detail, errorCode }
  }

  if (Array.isArray(data.detail)) {
    const formatted = data.detail
      .map((item: unknown) => {
        if (item && typeof item === 'object') {
          const entry = item as { loc?: unknown[]; msg?: string }
          const loc = Array.isArray(entry.loc) ? entry.loc.join('.') : 'Field'
          return `${loc}: ${entry.msg || 'Invalid value'}`
        }
        return String(item)
      })
      .join('; ')
    if (formatted) {
      return { message: formatted, errorCode }
    }
  }

  return { message: `Request failed with HTTP ${status}`, errorCode }
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  extraHeaders?: Record<string, string>
): Promise<T> {
  const url = `${API_BASE_URL}${path}`
  let response: Response

  try {
    response = await fetch(url, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(extraHeaders || {}),
        ...(options.headers || {}),
      },
    })
  } catch (err) {
    const msg = err instanceof Error ? err.message : 'Network error'
    throw new CustomerApiError(0, `Cannot connect to backend at ${API_BASE_URL}. (${msg})`)
  }

  const rawText = await response.text()
  let parsed: Record<string, unknown> = {}
  if (rawText) {
    try {
      parsed = JSON.parse(rawText) as Record<string, unknown>
    } catch {
      parsed = { detail: rawText }
    }
  }

  if (!response.ok) {
    const { message, errorCode } = parseApiErrorMessage(response.status, parsed)
    throw new CustomerApiError(response.status, message, parsed, errorCode)
  }

  return parsed as unknown as T
}

export async function listCustomers(
  params: CustomerListParams = {},
  headers?: Record<string, string>
): Promise<CustomerListResponse> {
  const query = new URLSearchParams()
  if (params.search && params.search.trim()) query.set('search', params.search.trim())
  if (params.country && params.country.trim()) query.set('country', params.country.trim())
  if (params.is_active !== undefined) query.set('is_active', String(params.is_active))
  if (params.page !== undefined) query.set('page', String(params.page))
  if (params.page_size !== undefined) query.set('page_size', String(params.page_size))

  const qs = query.toString()
  return requestJson<CustomerListResponse>(`/api/v1/customers${qs ? `?${qs}` : ''}`, { method: 'GET' }, headers)
}

export async function getCustomer(
  customerId: number,
  headers?: Record<string, string>
): Promise<CustomerResponse> {
  return requestJson<CustomerResponse>(`/api/v1/customers/${customerId}`, { method: 'GET' }, headers)
}

export async function createCustomer(
  payload: CustomerCreate,
  headers?: Record<string, string>
): Promise<CustomerResponse> {
  return requestJson<CustomerResponse>(
    '/api/v1/customers',
    { method: 'POST', body: JSON.stringify(payload) },
    headers
  )
}

export async function updateCustomer(
  customerId: number,
  payload: CustomerUpdate,
  headers?: Record<string, string>
): Promise<CustomerResponse> {
  return requestJson<CustomerResponse>(
    `/api/v1/customers/${customerId}`,
    { method: 'PUT', body: JSON.stringify(payload) },
    headers
  )
}

export async function updateCustomerStatus(
  customerId: number,
  payload: CustomerStatusUpdate,
  headers?: Record<string, string>
): Promise<CustomerResponse> {
  return requestJson<CustomerResponse>(
    `/api/v1/customers/${customerId}/status`,
    { method: 'PATCH', body: JSON.stringify(payload) },
    headers
  )
}
