import { useNavigate, useParams } from 'react-router-dom'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import type { NavItemId, WorkspaceId } from '@/types/workspace'
import {
  WORKSPACES,
  getVisibleCoreModules,
  getVisibleSupportingCapabilities,
} from '@/utils/modules'

export function WorkspaceSwitcher() {
  const { activeWorkspace, setWorkspace } = useWorkspace()
  const navigate = useNavigate()
  const { moduleId } = useParams<{ moduleId?: string }>()

  const handleChange = (nextWorkspace: WorkspaceId) => {
    setWorkspace(nextWorkspace)

    if (!moduleId) return

    if (moduleId === 'user-management' && nextWorkspace !== 'store_manager') {
      navigate('/dashboard')
      return
    }

    const visibleCore = getVisibleCoreModules(nextWorkspace)
    const visibleSys = getVisibleSupportingCapabilities(nextWorkspace)
    const currentId = moduleId as NavItemId
    const isStillVisible =
      visibleCore.some((m) => m.id === currentId) ||
      visibleSys.some((s) => s.id === currentId)

    if (!isStillVisible) {
      navigate('/dashboard')
    }
  }

  return (
    <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
      <span className="hidden xl:inline">Workspace:</span>
      <select
        aria-label="Switch workspace"
        value={activeWorkspace}
        onChange={(e) => handleChange(e.target.value as WorkspaceId)}
        className="rounded-lg border border-slate-300/90 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 shadow-sm transition-colors hover:border-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-slate-600 dark:focus:ring-blue-400/25"
      >
        {WORKSPACES.map((ws) => (
          <option key={ws.id} value={ws.id}>
            {ws.label}
          </option>
        ))}
      </select>
    </label>
  )
}
