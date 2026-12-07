import { StatusBadge } from '@/components/shared/StatusBadge'
import { useBackendHealth } from '@/hooks/useBackendHealth'

export function BackendStatusBadge() {
  const { data, isLoading, isError } = useBackendHealth()

  if (isLoading) {
    return (
      <StatusBadge variant="neutral" className="gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-slate-400" aria-hidden="true" />
        API: Checking
      </StatusBadge>
    )
  }
  if (isError || !data) {
    return (
      <StatusBadge variant="danger" className="gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-rose-500" aria-hidden="true" />
        API: Offline
      </StatusBadge>
    )
  }
  return (
    <StatusBadge variant="success" className="gap-1.5">
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
      API: {data.status}
    </StatusBadge>
  )
}
