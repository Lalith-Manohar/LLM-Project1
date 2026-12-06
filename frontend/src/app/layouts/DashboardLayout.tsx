import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Bell, Menu, Moon, Search, Sun, User, Users } from 'lucide-react'
import { Sidebar } from '@/components/navigation/Sidebar'
import { WorkspaceSwitcher } from '@/components/navigation/WorkspaceSwitcher'
import {
  BackendStatusBadge,
  Button,
  EmptyState,
  Input,
  Modal,
  StatusBadge,
} from '@/components/shared'
import { useTheme } from '@/contexts/ThemeContext'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { alertsApi } from '@/services/alertsApi'
import type { AlertItem } from '@/types/sys03'
import { getWorkspaceById } from '@/utils/modules'

interface DashboardLayoutProps {
  children: ReactNode
}

export function DashboardLayout({ children }: DashboardLayoutProps) {
  const { activeWorkspace } = useWorkspace()
  const { theme, toggleTheme } = useTheme()
  const currentWorkspace = getWorkspaceById(activeWorkspace)

  const [mobileOpen, setMobileOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [activeAlertCount, setActiveAlertCount] = useState<number>(0)
  const [recentAlerts, setRecentAlerts] = useState<AlertItem[]>([])

  const refreshHeaderAlerts = useCallback(async () => {
    try {
      const res = await alertsApi.listAlerts(
        { alert_status: 'active', limit: 5 },
        activeWorkspace,
      )
      setActiveAlertCount(res?.active_count ?? 0)
      setRecentAlerts(res?.items ?? [])
    } catch {
      // Keep header resilient when backend is offline or mocked in unrelated tests
    }
  }, [activeWorkspace])

  useEffect(() => {
    void refreshHeaderAlerts()
    const onUpdated = () => {
      void refreshHeaderAlerts()
    }
    window.addEventListener('nexora-alerts-updated', onUpdated)
    return () => window.removeEventListener('nexora-alerts-updated', onUpdated)
  }, [refreshHeaderAlerts])

  return (
    <div className="flex min-h-screen flex-col bg-[var(--nx-bg-app)] text-[var(--nx-text-primary)]">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-[#111a2e]">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            <Link to="/dashboard" className="flex items-baseline gap-2">
              <span className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                NEXORA
              </span>
              <span className="hidden text-xs text-slate-500 dark:text-slate-400 md:inline">
                Enterprise Retail Platform
              </span>
            </Link>

            <StatusBadge variant="info" className="hidden sm:inline-flex">
              <span data-testid="current-workspace-badge">
                Workspace: {currentWorkspace.label}
              </span>
            </StatusBadge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              aria-label="Open global search"
              onClick={() => setSearchOpen(true)}
              className="gap-1.5"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Search</span>
            </Button>

            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                aria-label="Open notifications"
                aria-expanded={notificationsOpen}
                onClick={() => {
                  setNotificationsOpen((prev) => !prev)
                  setProfileOpen(false)
                }}
                className="relative"
              >
                <Bell className="h-3.5 w-3.5" />
                {activeAlertCount > 0 && (
                  <span
                    data-testid="header-alert-count"
                    className="ml-1 inline-flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white"
                  >
                    {activeAlertCount}
                  </span>
                )}
              </Button>

              {notificationsOpen && (
                <div
                  role="region"
                  aria-label="Notifications panel"
                  className="absolute right-0 mt-2 w-72 rounded-lg border border-slate-200 bg-white p-4 shadow-lg dark:border-slate-800 dark:bg-[#111a2e]"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Notifications (SYS-03)
                    </span>
                    <Link
                      to="/dashboard/SYS-03"
                      onClick={() => setNotificationsOpen(false)}
                      className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Open Center
                    </Link>
                  </div>
                  {recentAlerts.length === 0 ? (
                    <EmptyState
                      title="No notifications"
                      description="No active alerts for the current workspace."
                      className="py-5"
                    />
                  ) : (
                    <ul className="space-y-2 text-xs">
                      {recentAlerts.map((a) => (
                        <li
                          key={a.id}
                          className="rounded border border-slate-200 p-2 dark:border-slate-700"
                        >
                          <div className="flex items-center justify-between font-semibold">
                            <span>{a.severity}</span>
                            <span className="font-mono text-[10px] text-slate-500">
                              {a.source_module}
                            </span>
                          </div>
                          <p className="mt-0.5 text-slate-700 dark:text-slate-200">{a.title}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            <Button
              variant="outline"
              size="sm"
              aria-label="Toggle theme"
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
              onClick={toggleTheme}
            >
              {theme === 'light' ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
            </Button>

            <BackendStatusBadge />
            <WorkspaceSwitcher />

            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                aria-label="Open profile menu"
                aria-expanded={profileOpen}
                onClick={() => {
                  setProfileOpen((prev) => !prev)
                  setNotificationsOpen(false)
                }}
                className="gap-1.5"
              >
                <User className="h-3.5 w-3.5" />
                <span className="hidden md:inline">Context</span>
              </Button>

              {profileOpen && (
                <div
                  role="menu"
                  aria-label="Profile menu"
                  className="absolute right-0 mt-2 w-64 rounded-lg border border-slate-200 bg-white p-3 text-sm shadow-lg dark:border-slate-800 dark:bg-[#111a2e]"
                >
                  <div className="border-b border-slate-100 pb-2 dark:border-slate-800">
                    <div className="font-medium text-slate-900 dark:text-slate-100">
                      {currentWorkspace.label}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      UI operational context (no login/RBAC)
                    </div>
                  </div>
                  <div className="mt-2 space-y-1">
                    <Link
                      to="/?select=1"
                      onClick={() => setProfileOpen(false)}
                      className="block rounded-md px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      All Workspaces Screen
                    </Link>
                    {activeWorkspace === 'store_manager' && (
                      <Link
                        to="/dashboard/user-management"
                        onClick={() => setProfileOpen(false)}
                        className="flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
                      >
                        <Users className="h-3.5 w-3.5" />
                        User Management
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        toggleTheme()
                        setProfileOpen(false)
                      }}
                      className="block w-full rounded-md px-2.5 py-1.5 text-left text-xs text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      Theme: {theme === 'light' ? 'Switch to Dark' : 'Switch to Light'}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      <div className="flex flex-1">
        <Sidebar mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
        <main className="min-w-0 flex-1 p-4 lg:p-6">{children}</main>
      </div>

      <Modal
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        title="Global Search"
        description="Unified search interface across NEXORA modules."
      >
        <div className="space-y-4">
          <Input
            label="Search modules or records"
            placeholder="Type a keyword..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <EmptyState
            icon={<Search className="h-5 w-5" />}
            title="Global search index not connected"
            description="No search backend is connected yet. Module search integrations will populate results here."
          />
        </div>
      </Modal>
    </div>
  )
}
