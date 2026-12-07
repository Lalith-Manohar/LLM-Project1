import { useNavigate, useParams } from 'react-router-dom'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import type { NavItemId, WorkspaceId } from '@/types/workspace'
import {
  WORKSPACES,
  getVisibleCoreModules,
  getVisibleSupportingCapabilities,
} from '@/utils/modules'

/**
 * Header workspace selector. Switching workspaces updates provenance headers and
 * automatically redirects out of modules or admin screens restricted for the new role.
 */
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
    <label className="inline-flex items-center gap-2 text-xs text-zinc-600 dark:text-zinc-300">
      <span className="hidden xl:inline">Workspace:</span>
      <select
        aria-label="Switch workspace"
        value={activeWorkspace}
        onChange={(e) => handleChange(e.target.value as WorkspaceId)}
        className="h-8 rounded-md border border-zinc-300/90 bg-white px-2.5 text-xs font-medium text-zinc-800 shadow-card transition-colors hover:border-zinc-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-[#2c2f38] dark:bg-[#141519] dark:text-zinc-100 dark:hover:border-zinc-600"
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
