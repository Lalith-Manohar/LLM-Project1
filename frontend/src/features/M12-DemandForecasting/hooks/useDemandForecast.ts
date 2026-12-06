import { useCallback, useEffect, useState } from 'react'
import type { WorkspaceId } from '@/types/workspace'
import {
  fetchCatalogSkus,
  fetchDemandQuarantine,
  fetchForecastHistory,
  fetchModelInfo,
  fetchModelMetrics,
  fetchSkuForecast,
  fetchSupportedHorizons,
  formatForecastApiError,
  postB2BAggregate,
  postDriftCheck,
  postForecast,
  postForecastPredict,
  postOperationalPredict,
} from '../services/forecastApi'
import type {
  B2BAggregateResponse,
  CatalogSkuOption,
  ForecastApiResponse,
  ForecastHistoryResponse,
  HistoricalFeaturesInput,
  ModelInfoResponse,
  ModelMetricsResponse,
  PaginatedQuarantineResponse,
  RetrainRunResponse,
  SkuForecastLookupResponse,
  SupportedHorizon,
  SupportedHorizonsResponse,
} from '../types'

export type ForecastInferenceMode =
  | 'auto_post'
  | 'predict_manual'
  | 'catalog_lookup'
  | 'operational_b2b'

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
  source_kind: 'uci_ml' | 'operational_b2b_ml' | 'operational_fallback' | 'persisted_mysql' | 'manual_ml'
  is_uci_baseline: boolean
  product_id: number | null
  status_flag?: string | null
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
    source_kind: res.is_auto_generated ? 'uci_ml' : 'manual_ml',
    is_uci_baseline: true,
    product_id: null,
    status_flag: res.status ?? null,
    persisted_to_db: false,
    persisted_count: 0,
    observation_date: res.observation_date ?? null,
    history_days: res.history_days ?? null,
    warnings: res.warnings ?? [],
    timestamp: res.timestamp,
  }
}

function normalizeFromCatalog(res: SkuForecastLookupResponse): NormalizedForecastResult {
  const isB2BMl = res.source === 'ml_historical' && res.model_version === 'phase1_b2b_lags'
  const sourceLabels: Record<string, string> = {
    ml_historical: isB2BMl ? 'Operational B2B ML (Daily Lags)' : 'UCI Historical ML Pipeline',
    persisted_mysql: 'Persisted MySQL Forecast',
    operational_fallback: 'Operational B2B Fallback (M01)',
  }
  const sourceKind = isB2BMl
    ? 'operational_b2b_ml'
    : res.source === 'ml_historical'
      ? 'uci_ml'
      : res.source === 'persisted_mysql'
        ? 'persisted_mysql'
        : 'operational_fallback'
  const statusFlag = res.persisted_runs?.[0]?.status_flag ?? null
  const warnings: string[] = []
  if (res.source === 'operational_fallback') {
    warnings.push(
      statusFlag === 'insufficient_history'
        ? 'Insufficient operational demand history (< 29 days of B2B observations). Showing deterministic M01 operational fallback instead of ML inference.'
        : 'SKU is not in the UCI baseline dataset; showing deterministic M01 operational fallback.'
    )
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
    source_kind: sourceKind,
    is_uci_baseline: res.is_uci_baseline,
    product_id: res.product_id,
    status_flag: statusFlag,
    persisted_to_db: res.persisted_to_db,
    persisted_count: res.persisted_runs?.length ?? 0,
    warnings,
    timestamp: res.generated_at,
  }
}

export function useDemandForecast(workspace: WorkspaceId, initialSku = '') {
  const trimmedInitialSku = initialSku.trim()
  const [searchQuery, setSearchQuery] = useState(trimmedInitialSku)
  const [catalogSkus, setCatalogSkus] = useState<CatalogSkuOption[]>([])
  const [selectedSku, setSelectedSku] = useState<string>(trimmedInitialSku || '85123A')

  useEffect(() => {
    if (trimmedInitialSku) {
      setSearchQuery(trimmedInitialSku)
      setSelectedSku(trimmedInitialSku)
    }
  }, [trimmedInitialSku])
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

  const [b2bStartDate, setB2bStartDate] = useState<string>('')
  const [b2bEndDate, setB2bEndDate] = useState<string>('')
  const [aggregatingB2B, setAggregatingB2B] = useState(false)
  const [b2bResult, setB2bResult] = useState<B2BAggregateResponse | null>(null)
  const [b2bError, setB2bError] = useState<string | null>(null)

  const [historyProductId, setHistoryProductId] = useState<string>('')
  const [historyData, setHistoryData] = useState<ForecastHistoryResponse | null>(null)
  const [historyOffset, setHistoryOffset] = useState(0)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [historyError, setHistoryError] = useState<string | null>(null)

  const [quarantineStatusFilter, setQuarantineStatusFilter] = useState<string>('')
  const [quarantineData, setQuarantineData] = useState<PaginatedQuarantineResponse | null>(null)
  const [quarantineOffset, setQuarantineOffset] = useState(0)
  const [loadingQuarantine, setLoadingQuarantine] = useState(false)
  const [quarantineError, setQuarantineError] = useState<string | null>(null)

  const [driftHorizon, setDriftHorizon] = useState<SupportedHorizon>(30)
  const [driftResult, setDriftResult] = useState<RetrainRunResponse | null>(null)
  const [runningDriftCheck, setRunningDriftCheck] = useState(false)
  const [driftError, setDriftError] = useState<string | null>(null)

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
        if (inferenceMode === 'operational_b2b') {
          const result = await postOperationalPredict(
            {
              sku_id: targetSku,
              horizons: selectedHorizons,
              persist: shouldPersist,
            },
            workspace
          )
          const normalized = normalizeFromCatalog(result)
          setForecast(normalized)
          if (result.product_id != null) {
            setHistoryProductId(String(result.product_id))
          }
        } else if (shouldPersist || inferenceMode === 'catalog_lookup') {
          const result = await fetchSkuForecast(
            targetSku,
            selectedHorizons,
            shouldPersist,
            workspace
          )
          const normalized = normalizeFromCatalog(result)
          setForecast(normalized)
          if (result.product_id != null) {
            setHistoryProductId(String(result.product_id))
          }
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

  const runB2BAggregation = useCallback(async () => {
    if (aggregatingB2B) return
    if (b2bStartDate && b2bEndDate && b2bStartDate > b2bEndDate) {
      setB2bError('Start date cannot be later than end date.')
      return
    }
    setAggregatingB2B(true)
    setB2bError(null)
    try {
      const res = await postB2BAggregate(
        {
          start_date: b2bStartDate || null,
          end_date: b2bEndDate || null,
        },
        workspace
      )
      setB2bResult(res)
    } catch (err) {
      setB2bError(formatForecastApiError(err))
    } finally {
      setAggregatingB2B(false)
    }
  }, [aggregatingB2B, b2bEndDate, b2bStartDate, workspace])

  const loadForecastHistory = useCallback(
    async (productIdOverride?: number, nextOffset = 0) => {
      const parsedId = productIdOverride ?? Number(historyProductId)
      if (!Number.isInteger(parsedId) || parsedId < 1) {
        setHistoryError('Enter a valid numeric M01 Product ID (>= 1) to load forecast history.')
        return
      }
      setLoadingHistory(true)
      setHistoryError(null)
      try {
        const res = await fetchForecastHistory(parsedId, 10, nextOffset, workspace)
        setHistoryData(res)
        setHistoryOffset(nextOffset)
      } catch (err) {
        setHistoryError(formatForecastApiError(err))
        setHistoryData(null)
      } finally {
        setLoadingHistory(false)
      }
    },
    [historyProductId, workspace]
  )

  const loadQuarantine = useCallback(
    async (nextOffset = 0, statusOverride?: string) => {
      const effectiveStatus = statusOverride !== undefined ? statusOverride : quarantineStatusFilter
      setLoadingQuarantine(true)
      setQuarantineError(null)
      try {
        const res = await fetchDemandQuarantine(
          {
            quarantine_status: effectiveStatus || undefined,
            limit: 10,
            offset: nextOffset,
          },
          workspace
        )
        setQuarantineData(res)
        setQuarantineOffset(nextOffset)
      } catch (err) {
        setQuarantineError(formatForecastApiError(err))
      } finally {
        setLoadingQuarantine(false)
      }
    },
    [quarantineStatusFilter, workspace]
  )

  useEffect(() => {
    void loadQuarantine(0)
  }, [loadQuarantine])

  const runDriftCheck = useCallback(async () => {
    if (runningDriftCheck) return
    setRunningDriftCheck(true)
    setDriftError(null)
    try {
      const res = await postDriftCheck(
        {
          horizon_days: driftHorizon,
          model_version: `b2b_drift_check_${driftHorizon}d`,
        },
        workspace
      )
      setDriftResult(res)
    } catch (err) {
      setDriftError(formatForecastApiError(err))
    } finally {
      setRunningDriftCheck(false)
    }
  }, [driftHorizon, runningDriftCheck, workspace])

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
    b2bStartDate,
    setB2bStartDate,
    b2bEndDate,
    setB2bEndDate,
    aggregatingB2B,
    b2bResult,
    b2bError,
    runB2BAggregation,
    historyProductId,
    setHistoryProductId,
    historyData,
    historyOffset,
    loadingHistory,
    historyError,
    loadForecastHistory,
    quarantineStatusFilter,
    setQuarantineStatusFilter,
    quarantineData,
    quarantineOffset,
    loadingQuarantine,
    quarantineError,
    loadQuarantine,
    driftHorizon,
    setDriftHorizon,
    driftResult,
    runningDriftCheck,
    driftError,
    runDriftCheck,
  }
}
