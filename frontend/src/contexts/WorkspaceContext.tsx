import { createContext, useContext, useState, type ReactNode } from 'react'
import type { WorkspaceId } from '@/types/workspace'

export const WORKSPACE_STORAGE_KEY = 'nexora.workspace'

const VALID_WORKSPACES: WorkspaceId[] = [
  'store_manager',
  'inventory_staff',
  'purchase_manager',
  'finance_staff',
]

function readStoredWorkspace(): WorkspaceId | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(WORKSPACE_STORAGE_KEY)
    if (raw && VALID_WORKSPACES.includes(raw as WorkspaceId)) {
      return raw as WorkspaceId
    }
  } catch {
    // Ignore storage errors in restricted environments.
  }
  return null
}

interface WorkspaceContextValue {
  /** UI-only operational context. Never treated as authentication, user identity, or RBAC. */
  activeWorkspace: WorkspaceId
  hasSavedWorkspace: boolean
  setWorkspace: (workspace: WorkspaceId) => void
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined)

interface WorkspaceProviderProps {
  children: ReactNode
  initialWorkspace?: WorkspaceId
}

export function WorkspaceProvider({ children, initialWorkspace }: WorkspaceProviderProps) {
  const [hasSavedWorkspace, setHasSavedWorkspace] = useState<boolean>(
    () => initialWorkspace !== undefined || readStoredWorkspace() !== null
  )
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceId>(
    () => initialWorkspace ?? readStoredWorkspace() ?? 'store_manager'
  )

  const setWorkspace = (workspace: WorkspaceId) => {
    setActiveWorkspace(workspace)
    setHasSavedWorkspace(true)
    try {
      window.localStorage.setItem(WORKSPACE_STORAGE_KEY, workspace)
    } catch {
      // Ignore storage errors in restricted environments.
    }
  }

  return (
    <WorkspaceContext.Provider value={{ activeWorkspace, hasSavedWorkspace, setWorkspace }}>
      {children}
    </WorkspaceContext.Provider>
  )
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext)
  if (!context) {
    throw new Error('useWorkspace must be used within a WorkspaceProvider')
  }
  return context
}
