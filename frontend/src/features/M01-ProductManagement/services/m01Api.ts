import { ApiError, apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'
import type {
  Category,
  CategoryCreatePayload,
  CategoryListParams,
  CategoryStatusPayload,
  CategoryUpdatePayload,
  PaginatedCategoryResponse,
  PaginatedProductResponse,
  Product,
  ProductCreatePayload,
  ProductListParams,
  ProductStatusPayload,
  ProductUpdatePayload,
  UomConversion,
  UomConversionCreatePayload,
} from '../types'

export function formatM01ApiError(err: unknown): {
  status: number | null
  message: string
} {
  if (err instanceof ApiError) {
    if (err.status === 503) {
      const base =
        typeof err.detail === 'string' && err.detail
          ? err.detail
          : 'Service temporarily unavailable (M09 / SYS-02 dependency not wired).'
      return { status: 503, message: `503 Service Unavailable: ${base}` }
    }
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
    return { status: err.status, message: err.message || 'M01 API request failed.' }
  }
  return {
    status: null,
    message: err instanceof Error ? err.message : 'Network error while contacting M01 API.',
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== '') {
      search.set(key, String(val))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function workspaceHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export function listProducts(
  params: ProductListParams,
  workspace: WorkspaceId
): Promise<PaginatedProductResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    search: params.search?.trim() || undefined,
    category_id: params.category_id,
    is_active: params.is_active,
    is_uci_baseline: params.is_uci_baseline,
    min_price: params.min_price?.trim() || undefined,
    max_price: params.max_price?.trim() || undefined,
    sort_by: params.sort_by || 'stock_code',
    sort_dir: params.sort_dir || 'asc',
  })
  return apiClient.get<PaginatedProductResponse>(`/api/v1/products${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export function getProduct(productId: number, workspace: WorkspaceId): Promise<Product> {
  return apiClient.get<Product>(`/api/v1/products/${productId}`, {
    headers: workspaceHeaders(workspace),
  })
}

export function createProduct(
  payload: ProductCreatePayload,
  workspace: WorkspaceId
): Promise<Product> {
  return apiClient.post<Product>('/api/v1/products', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export function updateProduct(
  productId: number,
  payload: ProductUpdatePayload,
  workspace: WorkspaceId
): Promise<Product> {
  return apiClient.put<Product>(`/api/v1/products/${productId}`, payload, {
    headers: workspaceHeaders(workspace),
  })
}

export function updateProductStatus(
  productId: number,
  payload: ProductStatusPayload,
  workspace: WorkspaceId
): Promise<Product> {
  return apiClient.patch<Product>(`/api/v1/products/${productId}/status`, payload, {
    headers: workspaceHeaders(workspace),
  })
}

export function listUomConversions(
  productId: number,
  workspace: WorkspaceId
): Promise<UomConversion[]> {
  return apiClient.get<UomConversion[]>(`/api/v1/products/${productId}/uom-conversions`, {
    headers: workspaceHeaders(workspace),
  })
}

export function rolloverUomConversion(
  productId: number,
  payload: UomConversionCreatePayload,
  workspace: WorkspaceId
): Promise<UomConversion> {
  return apiClient.post<UomConversion>(
    `/api/v1/products/${productId}/uom-conversions`,
    payload,
    {
      headers: workspaceHeaders(workspace),
    }
  )
}

export function listCategories(
  params: CategoryListParams,
  workspace: WorkspaceId
): Promise<PaginatedCategoryResponse> {
  const qs = buildQuery({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    search: params.search?.trim() || undefined,
    is_active: params.is_active,
  })
  return apiClient.get<PaginatedCategoryResponse>(`/api/v1/categories${qs}`, {
    headers: workspaceHeaders(workspace),
  })
}

export function getCategory(categoryId: number, workspace: WorkspaceId): Promise<Category> {
  return apiClient.get<Category>(`/api/v1/categories/${categoryId}`, {
    headers: workspaceHeaders(workspace),
  })
}

export function createCategory(
  payload: CategoryCreatePayload,
  workspace: WorkspaceId
): Promise<Category> {
  return apiClient.post<Category>('/api/v1/categories', payload, {
    headers: workspaceHeaders(workspace),
  })
}

export function updateCategory(
  categoryId: number,
  payload: CategoryUpdatePayload,
  workspace: WorkspaceId
): Promise<Category> {
  return apiClient.put<Category>(`/api/v1/categories/${categoryId}`, payload, {
    headers: workspaceHeaders(workspace),
  })
}

export function updateCategoryStatus(
  categoryId: number,
  payload: CategoryStatusPayload,
  workspace: WorkspaceId
): Promise<Category> {
  return apiClient.patch<Category>(`/api/v1/categories/${categoryId}/status`, payload, {
    headers: workspaceHeaders(workspace),
  })
}
