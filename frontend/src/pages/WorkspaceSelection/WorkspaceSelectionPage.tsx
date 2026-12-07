import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight, Building2, Moon, Package, ShoppingCart, Sun, Wallet } from 'lucide-react'
import {
  BackendStatusBadge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/shared'
import { useTheme } from '@/contexts/ThemeContext'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { demoUsersApi, type DemoUser } from '@/services/api/demoUsers'
import type { WorkspaceId } from '@/types/workspace'
import { getVisibleConsolidatedTabs, WORKSPACES } from '@/utils/modules'

const WORKSPACE_ICONS: Record<WorkspaceId, typeof Building2> = {
  store_manager: Building2,
  inventory_staff: Package,
  purchase_manager: ShoppingCart,
  finance_staff: Wallet,
}

const WORKSPACE_ICON_STYLES: Record<WorkspaceId, string> = {
  store_manager:
    'bg-blue-50 text-blue-600 ring-1 ring-blue-200/80 dark:bg-blue-950/70 dark:text-blue-400 dark:ring-blue-800/60',
  inventory_staff:
    'bg-teal-50 text-teal-600 ring-1 ring-teal-200/80 dark:bg-teal-950/70 dark:text-teal-400 dark:ring-teal-800/60',
  purchase_manager:
    'bg-indigo-50 text-indigo-600 ring-1 ring-indigo-200/80 dark:bg-indigo-950/70 dark:text-indigo-400 dark:ring-indigo-800/60',
  finance_staff:
    'bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200/80 dark:bg-emerald-950/70 dark:text-emerald-400 dark:ring-emerald-800/60',
}

const WORKSPACE_META = Object.fromEntries(WORKSPACES.map((w) => [w.id, w])) as Record<
  WorkspaceId,
  (typeof WORKSPACES)[number]
>

export function WorkspaceSelectionPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { hasSavedWorkspace, setWorkspace } = useWorkspace()
  const { theme, toggleTheme } = useTheme()
  const [demoUsers, setDemoUsers] = useState<DemoUser[] | null>(null)
  const [demoUsersError, setDemoUsersError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    demoUsersApi
      .list(true)
      .then((res) => {
        if (active && Array.isArray(res.items)) {
          setDemoUsers(res.items)
          setDemoUsersError(null)
        }
      })
      .catch((err) => {
        if (active) {
          setDemoUsers(null)
          setDemoUsersError(
            err instanceof Error
              ? `Unable to load demo users (${err.message}). Using default workspace cards.`
              : 'Unable to load demo users. Using default workspace cards.'
          )
        }
      })
    return () => {
      active = false
    }
  }, [])

  if (hasSavedWorkspace && searchParams.get('select') !== '1') {
    return <Navigate to="/dashboard" replace />
  }

  const handleSelectWorkspace = (workspaceId: WorkspaceId, demoUserKey?: string) => {
    setWorkspace(workspaceId, demoUserKey)
    navigate('/dashboard')
  }

  const cards =
    demoUsers !== null
      ? demoUsers.map((user) => ({
          key: user.user_key,
          workspaceId: user.assigned_workspace,
          title: user.display_name,
          description:
            WORKSPACE_META[user.assigned_workspace]?.shortDescription ??
            `Assigned workspace: ${user.assigned_workspace}`,
          demoUserKey: user.user_key,
        }))
      : WORKSPACES.map((ws) => ({
          key: ws.id,
          workspaceId: ws.id,
          title: ws.label,
          description: ws.shortDescription,
          demoUserKey: undefined,
        }))

  return (
    <div className="min-h-screen bg-[var(--nx-bg-app)] px-4 py-10 sm:py-12">
      <div className="nx-fade-in mx-auto max-w-4xl space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200/80 bg-white/80 px-4 py-2.5 shadow-card backdrop-blur-sm dark:border-slate-800/80 dark:bg-[#111a2e]/80">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-teal-600 text-xs font-bold text-white shadow-sm"
            >
              N
            </span>
            <span className="text-xs font-semibold uppercase tracking-widest text-slate-700 dark:text-slate-200">
              NEXORA Platform
            </span>
          </div>
          <div className="flex items-center gap-2">
            <BackendStatusBadge />
            <Button
              variant="outline"
              size="sm"
              aria-label="Toggle theme"
              onClick={toggleTheme}
            >
              {theme === 'light' ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
            </Button>
          </div>
        </div>

        <div className="space-y-2.5 text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-4xl">
            Welcome to NEXORA — Select Your Workspace
          </h1>
          <p className="mx-auto max-w-2xl text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Choose an operational workspace to open the unified retail management dashboard.
            Workspace selection configures UI navigation and demonstration-level authorization only; it does not represent real authentication.
          </p>
        </div>

        {demoUsersError && (
          <div
            role="alert"
            className="rounded-xl border border-amber-300/90 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
          >
            {demoUsersError}
          </div>
        )}

        {cards.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-center text-sm text-slate-600 dark:text-slate-300">
              No active demo users are available. Reactivate a demo user in Store Manager User Management.
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {cards.map((card) => {
              const Icon = WORKSPACE_ICONS[card.workspaceId] ?? Building2
              const iconStyle = WORKSPACE_ICON_STYLES[card.workspaceId] ?? WORKSPACE_ICON_STYLES.store_manager
              const workflowCount = getVisibleConsolidatedTabs(card.workspaceId).length
              return (
                <Card
                  key={card.key}
                  className="group flex flex-col justify-between transition-all duration-150 hover:-translate-y-0.5 hover:border-blue-400/80 hover:shadow-card-hover dark:hover:border-blue-500/80"
                >
                  <CardHeader className="border-b-0 pb-2">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${iconStyle}`}>
                        <Icon className="h-5 w-5" />
                      </div>
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                        {workflowCount} workflows
                      </span>
                    </div>
                    <CardTitle className="text-lg">{card.title}</CardTitle>
                    <CardDescription>{card.description}</CardDescription>
                  </CardHeader>
                  <CardContent className="pt-2">
                    <Button
                      className="w-full justify-between"
                      onClick={() => handleSelectWorkspace(card.workspaceId, card.demoUserKey)}
                    >
                      Open Workspace
                      <ArrowRight className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5" />
                    </Button>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        )}

        <p className="text-center text-xs text-slate-500 dark:text-slate-400">
          You can switch operational workspaces anytime from the dashboard header.
        </p>
      </div>
    </div>
  )
}
