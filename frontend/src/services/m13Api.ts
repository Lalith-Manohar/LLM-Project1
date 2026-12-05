import { apiRequest } from '@/services/api/client'
import type {
  M13CategoryOption,
  M13FilterParams,
  M13RevenueFilterParams,
  PriceCorrelationResponse,
  PriceDistributionResponse,
  RevenueContributionResponse,
} from '@/types/m13'

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      qs.set(key, String(value))
    }
  }
  const encoded = qs.toString()
  return encoded ? `?${encoded}` : ''
}

export const m13Api = {
  getPriceDistribution(
    params: M13FilterParams = {},
    signal?: AbortSignal,
  ): Promise<PriceDistributionResponse> {
    const query = buildQuery({
      source_origin: params.source_origin,
      category_id: params.category_id,
      stock_code: params.stock_code?.trim() || undefined,
      start_date: params.start_date,
      end_date: params.end_date,
      min_price: params.min_price,
      max_price: params.max_price,
    })
    return apiRequest<PriceDistributionResponse>(
      `/api/v1/intelligence/price-distribution${query}`,
      { signal },
    )
  },

  getPriceCorrelation(
    params: M13FilterParams = {},
    signal?: AbortSignal,
  ): Promise<PriceCorrelationResponse> {
    const query = buildQuery({
      source_origin: params.source_origin,
      category_id: params.category_id,
      stock_code: params.stock_code?.trim() || undefined,
      start_date: params.start_date,
      end_date: params.end_date,
      min_price: params.min_price,
      max_price: params.max_price,
    })
    return apiRequest<PriceCorrelationResponse>(
      `/api/v1/intelligence/price-correlation${query}`,
      { signal },
    )
  },

  getRevenueContribution(
    params: M13RevenueFilterParams = {},
    signal?: AbortSignal,
  ): Promise<RevenueContributionResponse> {
    const query = buildQuery({
      source_origin: params.source_origin,
      category_id: params.category_id,
      stock_code: params.stock_code?.trim() || undefined,
      start_date: params.start_date,
      end_date: params.end_date,
      min_price: params.min_price,
      max_price: params.max_price,
      granularity: params.granularity,
      limit: params.limit,
    })
    return apiRequest<RevenueContributionResponse>(
      `/api/v1/intelligence/revenue-contribution${query}`,
      { signal },
    )
  },

  async listCategories(): Promise<M13CategoryOption[]> {
    try {
      const payload = await apiRequest<
        M13CategoryOption[] | { items?: M13CategoryOption[] }
      >('/api/v1/categories')
      if (Array.isArray(payload)) {
        return payload
      }
      if (payload && Array.isArray(payload.items)) {
        return payload.items
      }
      return []
    } catch {
      return []
    }
  },
}
