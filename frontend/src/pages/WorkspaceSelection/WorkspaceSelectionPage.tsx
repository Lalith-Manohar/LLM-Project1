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

const WORKSPACE_META = Object.fromEntries(WORKSPACES.map((w) => [w.id, w])) as Record<
  WorkspaceId,
  (typeof WORKSPACES)[number]
>

/**
 * Page 1 (`/`): Operational workspace selector.
 * Loads active demo users from `/api/v1/demo-users` (falling back to static WORKSPACES
 * metadata when offline) without credential prompts, since NEXORA uses workspace provenance.
 */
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
    <div className="nx-dot-grid min-h-screen bg-[var(--nx-bg-app)] px-4 py-10 sm:py-14">
      <div className="nx-fade-in mx-auto max-w-4xl space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-zinc-200/90 bg-white/95 px-4 py-2.5 shadow-card dark:border-[#23252c] dark:bg-[#141519]/95">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="flex h-6 w-6 items-center justify-center rounded-md bg-zinc-900 text-[11px] font-bold text-white dark:bg-indigo-500"
            >
              N
            </span>
            <span className="text-xs font-semibold uppercase tracking-widest text-zinc-700 dark:text-zinc-200">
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
          <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-100 sm:text-4xl">
            Welcome to NEXORA — Select Your Workspace
          </h1>
          <p className="mx-auto max-w-2xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
            Choose an operational workspace to open the unified retail management dashboard.
            Workspace selection configures UI navigation and demonstration-level authorization only; it does not represent real authentication.
          </p>
        </div>

        {demoUsersError && (
          <div
            role="alert"
            className="rounded-lg border border-amber-300/90 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
          >
            {demoUsersError}
          </div>
        )}

        {cards.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-center text-sm text-zinc-600 dark:text-zinc-300">
              No active demo users are available. Reactivate a demo user in Store Manager User Management.
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {cards.map((card) => {
              const Icon = WORKSPACE_ICONS[card.workspaceId] ?? Building2
              const workflowCount = getVisibleConsolidatedTabs(card.workspaceId).length
              return (
                <Card
                  key={card.key}
                  className="group flex flex-col justify-between transition-all duration-150 hover:-translate-y-0.5 hover:border-indigo-400/80 hover:shadow-card-hover dark:hover:border-indigo-500/70"
                >
                  <CardHeader className="border-b-0 pb-2">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-200/80 bg-zinc-50 text-indigo-600 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-indigo-400">
                        <Icon className="h-4 w-4" />
                      </div>
                      <span className="rounded-md border border-zinc-200/80 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] font-medium text-zinc-600 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-zinc-300">
                        {workflowCount} workflows
                      </span>
                    </div>
                    <CardTitle className="text-base font-semibold">{card.title}</CardTitle>
                    <CardDescription className="text-xs leading-relaxed">{card.description}</CardDescription>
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

        <p className="text-center text-xs text-zinc-500 dark:text-zinc-400">
          Switch operational workspaces anytime from the dashboard command header.
        </p>
      </div>
    </div>
  )
}
