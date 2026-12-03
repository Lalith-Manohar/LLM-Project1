import { useCallback, useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  fetchCatalogSkus,
  fetchModelInfo,
  fetchModelMetrics,
  fetchSkuForecast,
  fetchSupportedHorizons,
  formatForecastApiError,
} from '../services/forecastApi'
import type {
  CatalogSkuOption,
  ModelInfoResponse,
  ModelMetricsResponse,
  SkuForecastLookupResponse,
  SupportedHorizon,
  SupportedHorizonsResponse,
} from '../types'

const DEFAULT_HORIZONS: SupportedHorizon[] = [7, 15, 30, 90]

export function useDemandForecast(workspace: WorkspaceId) {
  const [searchQuery, setSearchQuery] = useState('')
  const [catalogSkus, setCatalogSkus] = useState<CatalogSkuOption[]>([])
  const [selectedSku, setSelectedSku] = useState<string>('85123A')
  const [selectedHorizons, setSelectedHorizons] = useState<SupportedHorizon[]>(DEFAULT_HORIZONS)
  const [persistToDb, setPersistToDb] = useState<boolean>(false)

  const [forecast, setForecast] = useState<SkuForecastLookupResponse | null>(null)
  const [horizonsMeta, setHorizonsMeta] = useState<SupportedHorizonsResponse | null>(null)
  const [modelMetrics, setModelMetrics] = useState<ModelMetricsResponse | null>(null)
  const [modelInfo, setModelInfo] = useState<ModelInfoResponse | null>(null)

  const [loadingForecast, setLoadingForecast] = useState(false)
  const [loadingCatalog, setLoadingCatalog] = useState(false)
  const [loadingMeta, setLoadingMeta] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    setLoadingMeta(true)
    Promise.allSettled([
      fetchSupportedHorizons(workspace),
      fetchModelMetrics(workspace),
      fetchModelInfo(workspace),
    ])
      .then(([hRes, mRes, iRes]) => {
        if (!active) return
        if (hRes.status === 'fulfilled') setHorizonsMeta(hRes.value)
        if (mRes.status === 'fulfilled') setModelMetrics(mRes.value)
        if (iRes.status === 'fulfilled') setModelInfo(iRes.value)
      })
      .finally(() => {
        if (active) setLoadingMeta(false)
      })
    return () => {
      active = false
    }
  }, [workspace])

  useEffect(() => {
    let active = true
    setLoadingCatalog(true)
    fetchCatalogSkus(searchQuery, workspace, 25)
      .then((res) => {
        if (!active) return
        setCatalogSkus(res.items)
      })
      .catch(() => {
        if (active) setCatalogSkus([])
      })
      .finally(() => {
        if (active) setLoadingCatalog(false)
      })
    return () => {
      active = false
    }
  }, [searchQuery, workspace])

  const runForecast = useCallback(
    async (skuOverride?: string, persistOverride?: boolean) => {
      const targetSku = (skuOverride ?? selectedSku).trim()
      if (!targetSku) {
        setError('Please enter or select a valid SKU stock code.')
        return
      }
      if (selectedHorizons.length === 0) {
        setError('Select at least one forecast horizon (7, 15, 30, or 90 days).')
        return
      }
      setLoadingForecast(true)
      setError(null)
      try {
        const result = await fetchSkuForecast(
          targetSku,
          selectedHorizons,
          persistOverride ?? persistToDb,
          workspace
        )
        setForecast(result)
      } catch (err) {
        setError(formatForecastApiError(err))
      } finally {
        setLoadingForecast(false)
      }
    },
    [persistToDb, selectedHorizons, selectedSku, workspace]
  )

  const toggleHorizon = useCallback((h: SupportedHorizon) => {
    setSelectedHorizons((prev) =>
      prev.includes(h) ? prev.filter((item) => item !== h) : [...prev, h].sort((a, b) => a - b)
    )
  }, [])

  return {
    searchQuery,
    setSearchQuery,
    catalogSkus,
    selectedSku,
    setSelectedSku,
    selectedHorizons,
    toggleHorizon,
    persistToDb,
    setPersistToDb,
    forecast,
    horizonsMeta,
    modelMetrics,
    modelInfo,
    loadingForecast,
    loadingCatalog,
    loadingMeta,
    error,
    runForecast,
  }
}
