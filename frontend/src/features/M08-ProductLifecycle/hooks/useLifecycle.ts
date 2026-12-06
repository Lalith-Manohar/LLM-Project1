import { useCallback, useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  discontinueProduct,
  evaluateLifecycleBatch,
  fetchDeadStock,
  fetchLifecyclePortfolio,
  fetchLifecycleSettings,
  fetchLifecycleSkuDetail,
  resetLifecycleSettings,
  updateLifecycleSettings,
} from '../services/lifecycleApi'
import type {
  DeadStockResponse,
  DiscontinueProductRequest,
  LifecycleDetailResponse,
  LifecycleListResponse,
  LifecycleSettingsResponse,
  LifecycleSourceFilter,
  LifecycleStage,
} from '../types'

const refreshListeners = new Set<() => void>()

function notifyRefresh() {
  for (const listener of refreshListeners) {
    listener()
  }
}

function useSimpleQuery<T>(
  fetcher: () => Promise<T>,
  depsKey: string,
  enabled = true
) {
  const [data, setData] = useState<T | undefined>(undefined)
  const [isLoading, setIsLoading] = useState<boolean>(enabled)
  const [error, setError] = useState<unknown>(null)
  const [refreshTick, setRefreshTick] = useState(0)

  useEffect(() => {
    const listener = () => setRefreshTick((t) => t + 1)
    refreshListeners.add(listener)
    return () => {
      refreshListeners.delete(listener)
    }
  }, [])

  const refetch = useCallback(async () => {
    if (!enabled) {
      setIsLoading(false)
      return
    }
    setIsLoading(true)
    setError(null)
    try {
      const result = await fetcher()
      setData(result)
    } catch (err) {
      setError(err)
    } finally {
      setIsLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [depsKey, enabled, refreshTick])

  useEffect(() => {
    void refetch()
  }, [refetch])

  return { data, isLoading, error, refetch }
}

function useSimpleMutation<TArgs, TResult>(fn: (args: TArgs) => Promise<TResult>) {
  const [isPending, setIsPending] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const mutateAsync = async (args: TArgs): Promise<TResult> => {
    setIsPending(true)
    setError(null)
    try {
      const res = await fn(args)
      notifyRefresh()
      return res
    } catch (err) {
      setError(err)
      throw err
    } finally {
      setIsPending(false)
    }
  }

  const reset = () => setError(null)

  return { mutateAsync, isPending, error, reset }
}

export function useLifecyclePortfolio(
  params: {
    source_origin: LifecycleSourceFilter
    stage?: LifecycleStage | ''
    is_dormant_stock?: boolean
    search?: string
    page?: number
    page_size?: number
  },
  workspace: WorkspaceId,
  enabled = true
) {
  return useSimpleQuery<LifecycleListResponse>(
    () => fetchLifecyclePortfolio(params, workspace),
    JSON.stringify(['portfolio', params, workspace]),
    enabled
  )
}

export function useDeadStock(
  params: { source_origin: LifecycleSourceFilter; page?: number; page_size?: number },
  workspace: WorkspaceId,
  enabled = true
) {
  return useSimpleQuery<DeadStockResponse>(
    () => fetchDeadStock(params, workspace),
    JSON.stringify(['dead-stock', params, workspace]),
    enabled
  )
}

export function useLifecycleSettings(workspace: WorkspaceId, enabled = true) {
  return useSimpleQuery<LifecycleSettingsResponse>(
    () => fetchLifecycleSettings(workspace),
    JSON.stringify(['settings', workspace]),
    enabled
  )
}

export function useLifecycleSkuDetail(
  productIdentifier: number | string | null,
  workspace: WorkspaceId,
  lookupBy: 'auto' | 'stock_code' | 'id' = 'auto'
) {
  return useSimpleQuery<LifecycleDetailResponse>(
    () => fetchLifecycleSkuDetail(productIdentifier as number | string, workspace, lookupBy),
    JSON.stringify(['detail', productIdentifier, lookupBy, workspace]),
    productIdentifier !== null
  )
}

export function useLifecycleMutations(workspace: WorkspaceId) {
  const evaluateMutation = useSimpleMutation(
    (payload: { source_origin: LifecycleSourceFilter; stock_codes?: string[] }) =>
      evaluateLifecycleBatch(payload, workspace)
  )

  const discontinueMutation = useSimpleMutation(
    (vars: { productId: number; payload: DiscontinueProductRequest }) =>
      discontinueProduct(vars.productId, vars.payload, workspace)
  )

  const updateSettingsMutation = useSimpleMutation(
    (payload: Record<string, string | number | undefined>) =>
      updateLifecycleSettings(payload, workspace)
  )

  const resetSettingsMutation = useSimpleMutation((operatorRef?: string) =>
    resetLifecycleSettings(operatorRef, workspace)
  )

  return {
    evaluateMutation,
    discontinueMutation,
    updateSettingsMutation,
    resetSettingsMutation,
  }
}
