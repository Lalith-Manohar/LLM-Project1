import { Navigate, useParams } from 'react-router-dom'
import { DashboardLayout } from '@/app/layouts/DashboardLayout'
import { MODULE_PAGES } from '@/app/router/moduleRoutes'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ConsolidatedTabPage } from '@/pages/Dashboard/ConsolidatedTabPage'
import { AuditHistoryPage } from '@/system/AuditHistoryPage'
import { NotificationsPage } from '@/system/NotificationsPage'
import { ReportsExportsPage } from '@/system/ReportsExportsPage'
import { UserManagementPage } from '@/system/UserManagementPage'
import type { CoreModuleId } from '@/types/workspace'
import {
  getConsolidatedTabById,
  getTabModulesForWorkspace,
  getVisibleCoreModules,
} from '@/utils/modules'
import { WorkspaceDashboard } from '@/workspaces/WorkspaceDashboard'

export function DashboardPage() {
  const { moduleId, tabId } = useParams<{ moduleId?: string; tabId?: string }>()
  const { activeWorkspace } = useWorkspace()

  if (tabId) {
    const tab = getConsolidatedTabById(tabId)
    const allowedModules = tab ? getTabModulesForWorkspace(tab.id, activeWorkspace) : []
    if (!tab || allowedModules.length === 0) {
      return <Navigate to="/dashboard" replace />
    }
    return (
      <DashboardLayout>
        <div className="mx-auto max-w-7xl">
          <ConsolidatedTabPage tab={tab} allowedModules={allowedModules} />
        </div>
      </DashboardLayout>
    )
  }

  if (!moduleId) {
    return (
      <DashboardLayout>
        <div className="mx-auto max-w-7xl">
          <WorkspaceDashboard />
        </div>
      </DashboardLayout>
    )
  }

  if (moduleId === 'SYS-01') {
    return <Navigate to="/?select=1" replace />
  }

  if (moduleId === 'user-management') {
    if (activeWorkspace !== 'store_manager') {
      return <Navigate to="/dashboard" replace />
    }
    return (
      <DashboardLayout>
        <div className="mx-auto max-w-7xl">
          <UserManagementPage />
        </div>
      </DashboardLayout>
    )
  }

  if (moduleId === 'SYS-02' || moduleId === 'SYS-03' || moduleId === 'SYS-04') {
    const SystemPage =
      moduleId === 'SYS-02'
        ? AuditHistoryPage
        : moduleId === 'SYS-03'
          ? NotificationsPage
          : ReportsExportsPage
    return (
      <DashboardLayout>
        <div className="mx-auto max-w-7xl">
          <SystemPage />
        </div>
      </DashboardLayout>
    )
  }

  const visibleCore = getVisibleCoreModules(activeWorkspace)
  const isVisible = visibleCore.some((m) => m.id === moduleId)
  const PageComponent = MODULE_PAGES[moduleId as CoreModuleId]

  if (!isVisible || !PageComponent) {
    return <Navigate to="/dashboard" replace />
  }

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-7xl">
        <PageComponent />
      </div>
    </DashboardLayout>
  )
}
