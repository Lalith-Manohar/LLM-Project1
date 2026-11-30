import { useCallback, useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  fetchAnalyticsComparisons,
  fetchAnalyticsCountries,
  fetchAnalyticsSkuRankings,
  fetchAnalyticsSummary,
  fetchAnalyticsTimeSeries,
} from '../services/analyticsApi'
import type {
  AnalyticsComparisonsResponse,
  AnalyticsCountriesResponse,
  AnalyticsFilterParams,
  AnalyticsSkuRankingsResponse,
  AnalyticsSummaryResponse,
  AnalyticsTimeSeriesResponse,
} from '../types'

interface AnalyticsBundleState {
  summary: AnalyticsSummaryResponse | undefined
  timeseries: AnalyticsTimeSeriesResponse | undefined
  countries: AnalyticsCountriesResponse | undefined
  rankings: AnalyticsSkuRankingsResponse | undefined
  comparisons: AnalyticsComparisonsResponse | undefined
  isLoading: boolean
  error: unknown
}

export function useAnalyticsBundle(
  params: AnalyticsFilterParams,
  workspace: WorkspaceId,
  enabled: boolean
) {
  const [state, setState] = useState<AnalyticsBundleState>({
    summary: undefined,
    timeseries: undefined,
    countries: undefined,
    rankings: undefined,
    comparisons: undefined,
    isLoading: enabled,
    error: null,
  })

  const serializedParams = JSON.stringify(params)

  const load = useCallback(async () => {
    if (!enabled) {
      setState((prev) => ({ ...prev, isLoading: false }))
      return
    }
    const parsed: AnalyticsFilterParams = JSON.parse(serializedParams)
    setState((prev) => ({ ...prev, isLoading: true, error: null }))
    try {
      const summaryParams: AnalyticsFilterParams = {
        source_origin: parsed.source_origin,
        start_date: parsed.start_date,
        end_date: parsed.end_date,
        country: parsed.country,
        category_id: parsed.category_id,
        stock_code: parsed.stock_code,
      }
      const [summary, timeseries, countries, rankings, comparisons] = await Promise.all([
        fetchAnalyticsSummary(summaryParams, workspace),
        fetchAnalyticsTimeSeries({ ...summaryParams, granularity: parsed.granularity || 'month' }, workspace),
        fetchAnalyticsCountries(
          {
            source_origin: parsed.source_origin,
            start_date: parsed.start_date,
            end_date: parsed.end_date,
            category_id: parsed.category_id,
            stock_code: parsed.stock_code,
            limit: parsed.limit || 10,
          },
          workspace
        ),
        fetchAnalyticsSkuRankings(
          {
            ...summaryParams,
            order: parsed.order || 'top',
            sort_by: parsed.sort_by || 'revenue',
            page: parsed.page || 1,
            page_size: parsed.page_size || 12,
          },
          workspace
        ),
        fetchAnalyticsComparisons(
          {
            source_origin: parsed.source_origin,
            period_type: parsed.period_type || 'mom',
            end_date: parsed.end_date,
            country: parsed.country,
            category_id: parsed.category_id,
            stock_code: parsed.stock_code,
          },
          workspace
        ),
      ])
      setState({
        summary,
        timeseries,
        countries,
        rankings,
        comparisons,
        isLoading: false,
        error: null,
      })
    } catch (err) {
      setState((prev) => ({ ...prev, isLoading: false, error: err }))
    }
  }, [serializedParams, workspace, enabled])

  useEffect(() => {
    void load()
  }, [load])

  return {
    ...state,
    refetchAll: load,
  }
}
