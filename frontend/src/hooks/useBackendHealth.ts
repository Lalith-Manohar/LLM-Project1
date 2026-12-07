import { useEffect, useState } from 'react'
import { fetchHealthStatus } from '@/services/api/healthApi'
import type { HealthResponse } from '@/types/api'

interface BackendHealthState {
  data: HealthResponse | null
  isLoading: boolean
  isError: boolean
}

// Polls GET /health on mount so the header BackendStatusBadge can show whether
// the FastAPI server is reachable.
export function useBackendHealth(): BackendHealthState {
  const [state, setState] = useState<BackendHealthState>({
    data: null,
    isLoading: true,
    isError: false,
  })

  useEffect(() => {
    let active = true

    fetchHealthStatus()
      .then((data) => {
        if (active) setState({ data, isLoading: false, isError: false })
      })
      .catch(() => {
        if (active) setState({ data: null, isLoading: false, isError: true })
      })

    return () => {
      active = false
    }
  }, [])

  return state
}
