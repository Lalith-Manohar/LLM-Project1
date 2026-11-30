import { Link } from 'react-router-dom'
import { ArrowRight, Bell, Calendar, Clock, Layers } from 'lucide-react'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  StatusBadge,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { getVisibleCoreModules, getWorkspaceById } from '@/utils/modules'

export function WorkspaceDashboard() {
  const { activeWorkspace } = useWorkspace()
  const workspace = getWorkspaceById(activeWorkspace)
  const visibleModules = getVisibleCoreModules(activeWorkspace)

  const todayLabel = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date())

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="info">{workspace.label}</StatusBadge>
              <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                <Calendar className="h-3.5 w-3.5" />
                {todayLabel}
              </span>
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Welcome to {workspace.label}
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              {workspace.shortDescription}
            </p>
          </div>
          <div className="text-xs text-slate-500 dark:text-slate-400">
            {visibleModules.length} modules available in this workspace
          </div>
        </CardContent>
      </Card>

      <section aria-label="Quick-access modules" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Quick-Access Modules
          </h2>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visibleModules.map((mod) => (
            <Link
              key={mod.id}
              to={`/dashboard/${mod.id}`}
              className="group block focus:outline-none"
            >
              <Card className="h-full transition-colors group-hover:border-blue-400 dark:group-hover:border-blue-500">
                <CardHeader className="flex flex-row items-center justify-between border-b-0 pb-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400">
                      <Layers className="h-4 w-4" />
                    </div>
                    <span className="font-mono text-xs font-semibold text-teal-700 dark:text-teal-400">
                      {mod.id}
                    </span>
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:text-blue-600 dark:group-hover:text-blue-400" />
                </CardHeader>
                <CardContent className="pt-0">
                  <CardTitle className="text-sm">{mod.name}</CardTitle>
                  <CardDescription className="mt-1 text-xs">{mod.description}</CardDescription>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Recent Activity</CardTitle>
            <CardDescription>Cross-module operational events (SYS-02)</CardDescription>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={<Clock className="h-5 w-5" />}
              title="No recent activity"
              description="Operational activity will appear here once module integrations are connected."
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-sm">Notifications Summary</CardTitle>
              <CardDescription>Smart Alerts &amp; threshold notices (SYS-03)</CardDescription>
            </div>
            <Link
              to="/dashboard/SYS-03"
              className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              View All
            </Link>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={<Bell className="h-5 w-5" />}
              title="No active notifications"
              description="Alert summaries will appear here when SYS-03 is connected."
            />
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
