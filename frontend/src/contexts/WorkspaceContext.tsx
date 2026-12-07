import { createContext, useContext, useState, type ReactNode } from 'react'
import type { WorkspaceId } from '@/types/workspace'

export const WORKSPACE_STORAGE_KEY = 'nexora.workspace'
export const DEMO_USER_STORAGE_KEY = 'nexora.demo_user'

const DEFAULT_DEMO_USER_BY_WORKSPACE: Record<WorkspaceId, string> = {
  store_manager: 'demo_store_manager',
  inventory_staff: 'demo_inventory_staff',
  purchase_manager: 'demo_purchase_manager',
  finance_staff: 'demo_finance_staff',
}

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

function readStoredDemoUser(): string | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(DEMO_USER_STORAGE_KEY)
    return raw && raw.trim() ? raw.trim() : null
  } catch {
    return null
  }
}

interface WorkspaceContextValue {
  /** Demonstration workspace & user context. Not real authentication or security RBAC. */
  activeWorkspace: WorkspaceId
  activeDemoUserKey: string | null
  hasSavedWorkspace: boolean
  setWorkspace: (workspace: WorkspaceId, demoUserKey?: string) => void
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined)

interface WorkspaceProviderProps {
  children: ReactNode
  initialWorkspace?: WorkspaceId
}

/**
 * Provides active operational workspace (`store_manager`, `inventory_staff`, `purchase_manager`,
 * `finance_staff`) and `demo_user` provenance persisted to `localStorage`.
 * NOTE: UI context only — does not perform password authentication or cryptographic RBAC.
 */
export function WorkspaceProvider({ children, initialWorkspace }: WorkspaceProviderProps) {
  const [hasSavedWorkspace, setHasSavedWorkspace] = useState<boolean>(
    () => initialWorkspace !== undefined || readStoredWorkspace() !== null
  )
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceId>(
    () => initialWorkspace ?? readStoredWorkspace() ?? 'store_manager'
  )
  const [activeDemoUserKey, setActiveDemoUserKey] = useState<string | null>(
    () => readStoredDemoUser()
  )

  const setWorkspace = (workspace: WorkspaceId, demoUserKey?: string) => {
    const resolvedDemoKey = demoUserKey ?? DEFAULT_DEMO_USER_BY_WORKSPACE[workspace]
    setActiveWorkspace(workspace)
    setActiveDemoUserKey(resolvedDemoKey)
    setHasSavedWorkspace(true)
    try {
      window.localStorage.setItem(WORKSPACE_STORAGE_KEY, workspace)
      window.localStorage.setItem(DEMO_USER_STORAGE_KEY, resolvedDemoKey)
    } catch {
      // Ignore storage errors in restricted environments.
    }
  }

  return (
    <WorkspaceContext.Provider
      value={{ activeWorkspace, activeDemoUserKey, hasSavedWorkspace, setWorkspace }}
    >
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
