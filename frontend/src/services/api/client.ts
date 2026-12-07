const DEFAULT_API_BASE_URL = 'http://localhost:8000'

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, '')

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
}

function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const useSameOriginProxy =
    !import.meta.env.VITE_API_BASE_URL &&
    typeof window !== 'undefined' &&
    Boolean(window.location?.hostname) &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1'
  if (useSameOriginProxy) {
    return normalizedPath
  }
  return `${API_BASE_URL}${normalizedPath}`
}

/**
 * Shared HTTP client for FastAPI `/api/v1` calls.
 * Automatically attaches `X-NEXORA-Demo-User` from localStorage for backend provenance
 * and uses same-origin proxy paths when accessed via non-localhost hosts (e.g. ngrok).
 */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers, ...rest } = options
  const hasJsonBody = body !== undefined && !(body instanceof FormData)
  let storedDemoUser: string | null = null
  if (typeof window !== 'undefined') {
    try {
      storedDemoUser = window.localStorage.getItem('nexora.demo_user')
    } catch {
      storedDemoUser = null
    }
  }

  const response = await fetch(buildUrl(path), {
    ...rest,
    headers: {
      Accept: 'application/json',
      ...(hasJsonBody ? { 'Content-Type': 'application/json' } : {}),
      ...(storedDemoUser ? { 'X-NEXORA-Demo-User': storedDemoUser } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  })

  const contentType = response.headers.get('content-type') || ''
  const isJson = contentType.includes('application/json')
  const payload = response.status === 204
    ? undefined
    : isJson
      ? await response.json().catch(() => undefined)
      : await response.text().catch(() => undefined)

  if (!response.ok) {
    const detail = typeof payload === 'object' && payload !== null && 'detail' in payload
      ? (payload as { detail: unknown }).detail
      : payload
    const message = typeof detail === 'string' && detail
      ? detail
      : `Request failed with status ${response.status}`
    throw new ApiError(response.status, message, detail)
  }

  return payload as T
}

export const apiClient = {
  get: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'GET' }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'PATCH', body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: 'DELETE' }),
}
