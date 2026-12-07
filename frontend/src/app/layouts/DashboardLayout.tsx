import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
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

/**
 * Primary authenticated-free operational shell for `/dashboard/*`.
 * Hosts the sticky command topbar (Ctrl+K Search modal, SYS-03 alerts popover,
 * Theme toggle, BackendStatusBadge, WorkspaceSwitcher, Context menu) and Sidebar.
 */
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

  const notificationsRef = useRef<HTMLDivElement>(null)
  const profileRef = useRef<HTMLDivElement>(null)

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

  useEffect(() => {
    const handleGlobalKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setNotificationsOpen(false)
        setProfileOpen(false)
        setSearchOpen((prev) => !prev)
      }
    }
    window.addEventListener('keydown', handleGlobalKey)
    return () => window.removeEventListener('keydown', handleGlobalKey)
  }, [])

  useEffect(() => {
    if (!notificationsOpen && !profileOpen) return
    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node
      if (notificationsOpen && notificationsRef.current && !notificationsRef.current.contains(target)) {
        setNotificationsOpen(false)
      }
      if (profileOpen && profileRef.current && !profileRef.current.contains(target)) {
        setProfileOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setNotificationsOpen(false)
        setProfileOpen(false)
      }
    }
    document.addEventListener('mousedown', handlePointerDown)
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [notificationsOpen, profileOpen])

  return (
    <div className="flex min-h-screen flex-col bg-[var(--nx-bg-app)] text-[var(--nx-text-primary)]">
      <header className="sticky top-0 z-30 border-b border-zinc-200/90 bg-white/90 backdrop-blur-md dark:border-[#23252c] dark:bg-[#0b0c0e]/90">
        <div className="flex min-h-12 flex-wrap items-center justify-between gap-2 px-4 py-1.5 lg:px-5">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-zinc-600 transition-colors hover:bg-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-zinc-300 dark:hover:bg-[#1b1d22] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <Link
              to="/dashboard"
              className="flex items-center gap-2 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <span
                aria-hidden="true"
                className="flex h-6 w-6 items-center justify-center rounded-md bg-zinc-900 text-[11px] font-bold text-white dark:bg-indigo-500"
              >
                N
              </span>
              <span className="text-sm font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
                NEXORA
              </span>
              <span className="hidden border-l border-zinc-200 pl-2 text-xs text-zinc-500 dark:border-[#23252c] dark:text-zinc-400 md:inline">
                Retail Operations
              </span>
            </Link>

            <StatusBadge variant="info" className="hidden sm:inline-flex">
              <span data-testid="current-workspace-badge">
                Workspace: {currentWorkspace.label}
              </span>
            </StatusBadge>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              aria-label="Open global search"
              onClick={() => setSearchOpen(true)}
              className="gap-1.5 text-zinc-500 dark:text-zinc-400"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Search</span>
              <kbd className="hidden rounded border border-zinc-200 bg-zinc-50 px-1 py-0.5 font-mono text-[10px] text-zinc-400 dark:border-[#2c2f38] dark:bg-[#1b1d22] lg:inline">
                Ctrl K
              </kbd>
            </Button>

            <div ref={notificationsRef} className="relative">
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
                    className="ml-1 inline-flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold text-white"
                  >
                    {activeAlertCount}
                  </span>
                )}
              </Button>

              {notificationsOpen && (
                <div
                  role="region"
                  aria-label="Notifications panel"
                  className="nx-dropdown-in absolute right-0 mt-2 w-80 rounded-lg border border-zinc-200/90 bg-white p-3.5 shadow-dropdown dark:border-[#23252c] dark:bg-[#141519]"
                >
                  <div className="mb-2.5 flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                      Notifications (SYS-03)
                    </span>
                    <Link
                      to="/dashboard/SYS-03"
                      onClick={() => setNotificationsOpen(false)}
                      className="text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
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
                    <ul className="space-y-1.5 text-xs">
                      {recentAlerts.map((a) => (
                        <li
                          key={a.id}
                          className="rounded-md border border-zinc-200/80 p-2.5 transition-colors hover:bg-zinc-50 dark:border-[#23252c] dark:hover:bg-[#1b1d22]"
                        >
                          <div className="flex items-center justify-between font-semibold">
                            <span>{a.severity}</span>
                            <span className="font-mono text-[10px] text-zinc-500">
                              {a.source_module}
                            </span>
                          </div>
                          <p className="mt-0.5 text-zinc-700 dark:text-zinc-300">{a.title}</p>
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

            <div ref={profileRef} className="relative">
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
                  className="nx-dropdown-in absolute right-0 mt-2 w-64 rounded-lg border border-zinc-200/90 bg-white p-3 text-sm shadow-dropdown dark:border-[#23252c] dark:bg-[#141519]"
                >
                  <div className="border-b border-zinc-100 pb-2 dark:border-[#23252c]">
                    <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                      {currentWorkspace.label}
                    </div>
                    <div className="text-[11px] text-zinc-500 dark:text-zinc-400">
                      UI operational context (no login/RBAC)
                    </div>
                  </div>
                  <div className="mt-2 space-y-0.5">
                    <Link
                      to="/?select=1"
                      onClick={() => setProfileOpen(false)}
                      className="block rounded-md px-2.5 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
                    >
                      All Workspaces Screen
                    </Link>
                    {activeWorkspace === 'store_manager' && (
                      <Link
                        to="/dashboard/user-management"
                        onClick={() => setProfileOpen(false)}
                        className="flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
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
                      className="block w-full rounded-md px-2.5 py-1.5 text-left text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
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
        <main className="nx-fade-in min-w-0 flex-1 p-4 sm:p-6 lg:p-7">{children}</main>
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
