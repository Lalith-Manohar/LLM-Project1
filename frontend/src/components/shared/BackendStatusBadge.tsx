import { StatusBadge } from '@/components/shared/StatusBadge'
import { useBackendHealth } from '@/hooks/useBackendHealth'

export function BackendStatusBadge() {
  const { data, isLoading, isError } = useBackendHealth()

  if (isLoading) {
    return <StatusBadge variant="neutral">API: Checking</StatusBadge>
  }
  if (isError || !data) {
    return <StatusBadge variant="danger">API: Offline</StatusBadge>
  }
  return <StatusBadge variant="success">API: {data.status}</StatusBadge>
}
