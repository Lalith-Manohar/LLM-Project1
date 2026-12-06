import { useCallback, useEffect, useRef, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  evaluatePlannerSku,
  fetchPlannerRecommendations,
  formatPlannerApiError,
  refreshPlannerPortfolio,
} from '../services/plannerApi'
import type {
  PlannerRecommendationsResponse,
  PlannerRefreshResponse,
  PlannerSkuEvaluation,
  RiskStatus,
} from '../types'

export function usePredictivePlanner(workspace: WorkspaceId, initialSearch = '') {
  const trimmedInitialSearch = initialSearch.trim()
  const [horizonDays, setHorizonDays] = useState<number>(30)
  const [riskFilter, setRiskFilter] = useState<RiskStatus | ''>('')
  const [searchQuery, setSearchQuery] = useState<string>(trimmedInitialSearch)
  const [page, setPage] = useState<number>(1)
  const hadContextRef = useRef(Boolean(trimmedInitialSearch))

  useEffect(() => {
    if (trimmedInitialSearch) {
      hadContextRef.current = true
      setSearchQuery(trimmedInitialSearch)
      setPage(1)
    } else if (hadContextRef.current) {
      hadContextRef.current = false
      setSearchQuery('')
      setSelectedEvaluation(null)
      setPage(1)
    }
  }, [trimmedInitialSearch])

  const [data, setData] = useState<PlannerRecommendationsResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const [selectedEvaluation, setSelectedEvaluation] = useState<PlannerSkuEvaluation | null>(null)
  const [evaluatingSku, setEvaluatingSku] = useState<boolean>(false)

  const [refreshing, setRefreshing] = useState<boolean>(false)
  const [refreshResult, setRefreshResult] = useState<PlannerRefreshResponse | null>(null)
  const [refreshError, setRefreshError] = useState<string | null>(null)

  const loadRecommendations = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchPlannerRecommendations(
        {
          horizon_days: horizonDays,
          risk_status: riskFilter,
          search: searchQuery,
          page,
          page_size: 25,
        },
        workspace
      )
      setData(res)
    } catch (err) {
      setError(formatPlannerApiError(err))
    } finally {
      setLoading(false)
    }
  }, [horizonDays, page, riskFilter, searchQuery, workspace])

  useEffect(() => {
    void loadRecommendations()
  }, [loadRecommendations])

  const inspectSku = useCallback(
    async (productId: number) => {
      setEvaluatingSku(true)
      try {
        const res = await evaluatePlannerSku(
          { product_id: productId, horizon_days: horizonDays },
          workspace
        )
        setSelectedEvaluation(res.evaluation)
      } catch (err) {
        setError(formatPlannerApiError(err))
      } finally {
        setEvaluatingSku(false)
      }
    },
    [horizonDays, workspace]
  )

  const refreshAndEmitAlerts = useCallback(async () => {
    if (refreshing) return
    setRefreshing(true)
    setRefreshError(null)
    try {
      const res = await refreshPlannerPortfolio(
        {
          horizon_days: horizonDays,
          search: searchQuery.trim() || null,
        },
        workspace
      )
      setRefreshResult(res)
      await loadRecommendations()
    } catch (err) {
      setRefreshError(formatPlannerApiError(err))
    } finally {
      setRefreshing(false)
    }
  }, [horizonDays, loadRecommendations, refreshing, searchQuery, workspace])

  return {
    horizonDays,
    setHorizonDays: (h: number) => {
      setHorizonDays(h)
      setPage(1)
    },
    riskFilter,
    setRiskFilter: (r: RiskStatus | '') => {
      setRiskFilter(r)
      setPage(1)
    },
    searchQuery,
    setSearchQuery: (q: string) => {
      setSearchQuery(q)
      setPage(1)
    },
    page,
    setPage,
    data,
    loading,
    error,
    reload: loadRecommendations,
    selectedEvaluation,
    setSelectedEvaluation,
    evaluatingSku,
    inspectSku,
    refreshing,
    refreshResult,
    refreshError,
    refreshAndEmitAlerts,
  }
}
