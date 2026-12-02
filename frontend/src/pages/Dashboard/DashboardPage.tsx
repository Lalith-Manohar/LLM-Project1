import { Navigate, useParams } from 'react-router-dom'
import { DashboardLayout } from '@/app/layouts/DashboardLayout'
import { MODULE_PAGES } from '@/app/router/moduleRoutes'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { AuditHistoryPage } from '@/system/AuditHistoryPage'
import { NotificationsPage } from '@/system/NotificationsPage'
import { ReportsExportsPage } from '@/system/ReportsExportsPage'
import { UserManagementPage } from '@/system/UserManagementPage'
import type { CoreModuleId } from '@/types/workspace'
import { getVisibleCoreModules } from '@/utils/modules'
import { WorkspaceDashboard } from '@/workspaces/WorkspaceDashboard'

export function DashboardPage() {
  const { moduleId } = useParams<{ moduleId?: string }>()
  const { activeWorkspace } = useWorkspace()

  if (!moduleId) {
    return (
      <DashboardLayout>
        <div className="mx-auto max-w-6xl">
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
        <div className="mx-auto max-w-6xl">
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
        <div className="mx-auto max-w-6xl">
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
      <div className="mx-auto max-w-6xl">
        <PageComponent />
      </div>
    </DashboardLayout>
  )
}
