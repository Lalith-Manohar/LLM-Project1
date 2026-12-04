import { useCallback, useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  fetchCatalogSkus,
  fetchModelInfo,
  fetchModelMetrics,
  fetchSkuForecast,
  fetchSupportedHorizons,
  formatForecastApiError,
  postForecast,
  postForecastPredict,
} from '../services/forecastApi'
import type {
  CatalogSkuOption,
  ForecastApiResponse,
  HistoricalFeaturesInput,
  ModelInfoResponse,
  ModelMetricsResponse,
  SkuForecastLookupResponse,
  SupportedHorizon,
  SupportedHorizonsResponse,
} from '../types'

export type ForecastInferenceMode = 'auto_post' | 'predict_manual' | 'catalog_lookup'

export interface NormalizedForecastResult {
  stock_code: string
  horizons: number[]
  predictions: Record<string, number>
  forecast_details: {
    horizon_days: number
    predicted_demand: number
    model_name: string
    wape?: number | null
  }[]
  model_version: string
  source_label: string
  persisted_to_db: boolean
  persisted_count: number
  observation_date?: string | null
  history_days?: number | null
  warnings: string[]
  timestamp: string
}

const DEFAULT_HORIZONS: SupportedHorizon[] = [7, 15, 30, 90]

const DEFAULT_MANUAL_FEATURES: HistoricalFeaturesInput = {
  lag_1: 12,
  lag_7: 15,
  lag_14: 10,
  lag_28: 14,
  rolling_mean_7: 13.5,
  rolling_mean_28: 12.8,
}

function normalizeFromPost(res: ForecastApiResponse, endpointLabel: string): NormalizedForecastResult {
  const details = (res.horizon_details ?? []).map((d) => ({
    horizon_days: d.horizon_days,
    predicted_demand: Math.max(0, Number(d.predicted_demand) || 0),
    model_name: d.model_name,
    wape: d.wape ?? null,
  }))
  const clampedPredictions: Record<string, number> = {}
  for (const [k, v] of Object.entries(res.predictions ?? {})) {
    clampedPredictions[k] = Math.max(0, Number(v) || 0)
  }
  return {
    stock_code: res.stock_code,
    horizons: res.horizons,
    predictions: clampedPredictions,
    forecast_details: details,
    model_version: res.model_version,
    source_label: res.is_auto_generated ? `${endpointLabel} (Auto CSV Features)` : `${endpointLabel} (Manual Features)`,
    persisted_to_db: false,
    persisted_count: 0,
    observation_date: res.observation_date ?? null,
    history_days: res.history_days ?? null,
    warnings: res.warnings ?? [],
    timestamp: res.timestamp,
  }
}

function normalizeFromCatalog(res: SkuForecastLookupResponse): NormalizedForecastResult {
  const sourceLabels: Record<string, string> = {
    ml_historical: 'ML Historical Pipeline',
    persisted_mysql: 'Persisted MySQL Forecast',
    operational_fallback: 'Operational Fallback (M01)',
  }
  return {
    stock_code: res.stock_code,
    horizons: res.horizons,
    predictions: Object.fromEntries(
      Object.entries(res.predictions ?? {}).map(([k, v]) => [k, Math.max(0, Number(v) || 0)])
    ),
    forecast_details: (res.forecast_details ?? []).map((d) => ({
      horizon_days: d.horizon_days,
      predicted_demand: Math.max(0, Number(d.predicted_demand) || 0),
      model_name: d.model_name,
      wape: d.wape ?? null,
    })),
    model_version: res.model_version,
    source_label: sourceLabels[res.source] ?? res.source,
    persisted_to_db: res.persisted_to_db,
    persisted_count: res.persisted_runs?.length ?? 0,
    warnings: [],
    timestamp: res.generated_at,
  }
}

export function useDemandForecast(workspace: WorkspaceId) {
  const [searchQuery, setSearchQuery] = useState('')
  const [catalogSkus, setCatalogSkus] = useState<CatalogSkuOption[]>([])
  const [selectedSku, setSelectedSku] = useState<string>('85123A')
  const [selectedHorizons, setSelectedHorizons] = useState<SupportedHorizon[]>(DEFAULT_HORIZONS)
  const [inferenceMode, setInferenceMode] = useState<ForecastInferenceMode>('auto_post')
  const [persistToDb, setPersistToDb] = useState<boolean>(false)
  const [manualFeatures, setManualFeatures] = useState<HistoricalFeaturesInput>(DEFAULT_MANUAL_FEATURES)

  const [forecast, setForecast] = useState<NormalizedForecastResult | null>(null)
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
        const shouldPersist = persistOverride ?? persistToDb
        if (shouldPersist || inferenceMode === 'catalog_lookup') {
          const result = await fetchSkuForecast(
            targetSku,
            selectedHorizons,
            shouldPersist,
            workspace
          )
          setForecast(normalizeFromCatalog(result))
        } else if (inferenceMode === 'predict_manual') {
          const result = await postForecastPredict(
            {
              stock_code: targetSku,
              horizons: selectedHorizons,
              features: manualFeatures,
            },
            workspace
          )
          setForecast(normalizeFromPost(result, 'POST /api/v1/forecast/predict'))
        } else {
          const result = await postForecast(
            {
              stock_code: targetSku,
              horizons: selectedHorizons,
            },
            workspace
          )
          setForecast(normalizeFromPost(result, 'POST /api/v1/forecast/'))
        }
      } catch (err) {
        setError(formatForecastApiError(err))
      } finally {
        setLoadingForecast(false)
      }
    },
    [inferenceMode, manualFeatures, persistToDb, selectedHorizons, selectedSku, workspace]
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
    inferenceMode,
    setInferenceMode,
    manualFeatures,
    setManualFeatures,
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
