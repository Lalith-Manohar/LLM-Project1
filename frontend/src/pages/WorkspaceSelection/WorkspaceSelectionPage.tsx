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
import { WORKSPACES } from '@/utils/modules'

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
    <div className="min-h-screen bg-[var(--nx-bg-app)] px-4 py-12">
      <div className="mx-auto max-w-4xl space-y-8">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-widest text-blue-600 dark:text-teal-400">
            NEXORA Platform
          </span>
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

        <div className="space-y-2 text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-4xl">
            Welcome to NEXORA — Select Your Workspace
          </h1>
          <p className="mx-auto max-w-2xl text-sm text-slate-600 dark:text-slate-400">
            Choose an operational workspace to open the unified retail management dashboard.
            Workspace selection configures UI navigation and demonstration-level authorization only; it does not represent real authentication.
          </p>
        </div>

        {demoUsersError && (
          <div
            role="alert"
            className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
          >
            {demoUsersError}
          </div>
        )}

        {cards.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-center text-sm text-slate-600">
              No active demo users are available. Reactivate a demo user in Store Manager User Management.
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {cards.map((card) => {
              const Icon = WORKSPACE_ICONS[card.workspaceId] ?? Building2
              return (
                <Card
                  key={card.key}
                  className="flex flex-col justify-between transition-colors hover:border-blue-400 dark:hover:border-blue-500"
                >
                  <CardHeader className="border-b-0 pb-2">
                    <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400">
                      <Icon className="h-5 w-5" />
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
                      <ArrowRight className="h-4 w-4" />
                    </Button>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
