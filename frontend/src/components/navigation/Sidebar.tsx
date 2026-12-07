import { useEffect, useState } from 'react'
import { NavLink, useParams } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Boxes,
  CalendarRange,
  ChevronDown,
  ClipboardList,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  Layers,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Receipt,
  ShoppingBag,
  Sparkles,
  Truck,
  Users,
  X,
} from 'lucide-react'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import type { ModuleGroupName } from '@/types/workspace'
import { cn } from '@/utils/cn'
import {
  CORE_MODULES,
  getConsolidatedTabById,
  getTabModulesForWorkspace,
  getVisibleConsolidatedTabs,
} from '@/utils/modules'

const SIDEBAR_COLLAPSED_KEY = 'nexora.sidebarCollapsed'

const MODULE_GROUPS: ModuleGroupName[] = [
  'Group 1 — Retail Foundation',
  'Group 2 — Business Intelligence',
  'Group 3 — Inventory & Procurement',
  'Group 4 — AI & Predictive Intelligence',
  'Group 5 — Business Operations',
]

const TAB_ICONS: Record<string, typeof Layers> = {
  'catalog-suppliers': Package,
  'sales-orders': ShoppingBag,
  'business-insights': BarChart3,
  'seasonality-lifecycle': CalendarRange,
  'inventory-movements': Boxes,
  'procurement-planning': ClipboardList,
  'forecasting-planning': Sparkles,
  'anomaly-detection': AlertTriangle,
  returns: Layers,
  finance: Receipt,
  'shipping-delivery': Truck,
}

function readInitialCollapsed(): boolean {
  if (typeof window === 'undefined') return false
  try {
    return window.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === 'true'
  } catch {
    return false
  }
}

interface SidebarProps {
  mobileOpen: boolean
  onCloseMobile: () => void
}

/**
 * Compact monochromatic Linear-inspired navigation rail.
 * Filters consolidated tabs by activeWorkspace permissions and renders
 * as a true hidden-when-closed drawer below `lg` to prevent tablet edge peeking.
 */
export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const { activeWorkspace } = useWorkspace()
  const { moduleId, tabId } = useParams<{ moduleId?: string; tabId?: string }>()
  const visibleTabs = getVisibleConsolidatedTabs(activeWorkspace)

  const activeGroup =
    getConsolidatedTabById(tabId)?.group ??
    CORE_MODULES.find((m) => m.id === moduleId)?.group

  const [collapsed, setCollapsed] = useState<boolean>(readInitialCollapsed)
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>(() =>
    activeGroup ? { [activeGroup]: true } : {}
  )

  useEffect(() => {
    if (activeGroup) {
      setExpandedGroups((prev) => (prev[activeGroup] ? prev : { ...prev, [activeGroup]: true }))
    }
  }, [activeGroup])

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev
      try {
        window.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(next))
      } catch {
        // Ignore storage errors.
      }
      return next
    })
  }

  const toggleGroup = (group: string) => {
    setExpandedGroups((prev) => ({ ...prev, [group]: !prev[group] }))
  }

  const linkClass = (isActive: boolean) =>
    cn(
      'relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500',
      collapsed && 'justify-center px-2',
      isActive
        ? 'bg-indigo-500/10 font-medium text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-0.5 before:rounded-full before:bg-indigo-600 dark:before:bg-indigo-400'
        : 'text-zinc-600 hover:bg-zinc-200/70 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-[#1b1d22] dark:hover:text-zinc-100'
    )

  return (
    <>
      {mobileOpen && (
        <div
          className="nx-backdrop-in fixed inset-0 z-40 bg-zinc-950/60 backdrop-blur-[1px] lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Sidebar navigation"
        data-collapsed={collapsed ? 'true' : 'false'}
        className={cn(
          'flex-col border-r border-zinc-200/90 bg-[#f4f4f5] text-zinc-800 transition-[width] duration-200 ease-out dark:border-[#23252c] dark:bg-[#111215] dark:text-zinc-200',
          mobileOpen
            ? 'fixed inset-y-0 left-0 z-50 flex overflow-hidden shadow-modal lg:static lg:z-auto lg:shadow-none'
            : 'hidden lg:flex',
          collapsed ? 'w-16' : 'w-60'
        )}
      >
        <div className="flex h-11 items-center justify-between border-b border-zinc-200/80 px-3 dark:border-[#23252c]">
          {!collapsed && (
            <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              Navigation ({visibleTabs.length})
            </span>
          )}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-zinc-200/70 hover:text-zinc-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-zinc-400 dark:hover:bg-[#1b1d22] dark:hover:text-zinc-100 lg:inline-flex"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation"
              className="rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-zinc-200/70 hover:text-zinc-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-zinc-400 dark:hover:bg-[#1b1d22] dark:hover:text-zinc-100 lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="nx-scrollbar flex-1 space-y-3.5 overflow-y-auto px-2 py-3">
          <NavLink
            to="/dashboard"
            end
            onClick={onCloseMobile}
            title="Dashboard"
            className={({ isActive }) => linkClass(isActive)}
          >
            <LayoutDashboard className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
            {!collapsed && <span>Dashboard</span>}
          </NavLink>

          <div className="space-y-2.5">
            {MODULE_GROUPS.map((group) => {
              const groupTabs = visibleTabs.filter((t) => t.group === group)
              if (groupTabs.length === 0) return null
              const shortGroup = group.replace(/^Group \d+ — /, '')
              const isExpanded = collapsed || Boolean(expandedGroups[group])

              return (
                <div key={group}>
                  {!collapsed && (
                    <button
                      type="button"
                      onClick={() => toggleGroup(group)}
                      aria-expanded={isExpanded}
                      className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wider text-zinc-500 transition-colors hover:bg-zinc-200/60 hover:text-zinc-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-zinc-400 dark:hover:bg-[#1b1d22] dark:hover:text-zinc-200"
                    >
                      <span>{shortGroup}</span>
                      <ChevronDown
                        className={cn(
                          'h-3.5 w-3.5 transition-transform duration-150',
                          !isExpanded && '-rotate-90'
                        )}
                      />
                    </button>
                  )}

                  {isExpanded && (
                    <ul className="mt-1 space-y-0.5">
                      {groupTabs.map((tab) => {
                        const tabMods = getTabModulesForWorkspace(tab.id, activeWorkspace)
                        const modCodeSummary = tabMods.map((m) => m.id).join('+')
                        const TabIcon = TAB_ICONS[tab.id] ?? Activity
                        return (
                          <li key={tab.id}>
                            <NavLink
                              to={`/dashboard/tab/${tab.id}`}
                              onClick={onCloseMobile}
                              title={`${tab.name} (${modCodeSummary})`}
                              className={({ isActive }) => linkClass(isActive)}
                            >
                              {collapsed ? (
                                <span className="font-mono text-[11px] font-semibold">
                                  {tabMods[0]?.id ?? tab.moduleIds[0]}
                                </span>
                              ) : (
                                <>
                                  <TabIcon className="h-3.5 w-3.5 shrink-0 opacity-75" />
                                  <span className="flex-1 truncate">{tab.name}</span>
                                  <span className="shrink-0 rounded border border-zinc-200/80 bg-white/80 px-1 py-0.5 font-mono text-[10px] font-medium text-zinc-500 dark:border-[#2c2f38] dark:bg-[#141519] dark:text-zinc-400">
                                    {modCodeSummary}
                                  </span>
                                </>
                              )}
                            </NavLink>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </div>
              )
            })}
          </div>

          <div className="border-t border-zinc-200/80 pt-3 dark:border-[#23252c]">
            {!collapsed && (
              <div className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                System
              </div>
            )}
            <ul className="space-y-0.5">
              {activeWorkspace === 'store_manager' && (
                <li>
                  <NavLink
                    to="/dashboard/user-management"
                    onClick={onCloseMobile}
                    title="User Management"
                    className={({ isActive }) => linkClass(isActive)}
                  >
                    <Users className="h-3.5 w-3.5 shrink-0 opacity-75" />
                    {!collapsed && <span>User Management</span>}
                  </NavLink>
                </li>
              )}
              <li>
                <NavLink
                  to="/dashboard/SYS-02"
                  onClick={onCloseMobile}
                  title="SYS-02 — Centralized History & Audit"
                  className={({ isActive }) => linkClass(isActive)}
                >
                  <History className="h-3.5 w-3.5 shrink-0 opacity-75" />
                  {!collapsed && <span>History &amp; Audit</span>}
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/dashboard/SYS-03"
                  onClick={onCloseMobile}
                  title="SYS-03 — Smart Alerts"
                  className={({ isActive }) => linkClass(isActive)}
                >
                  <Bell className="h-3.5 w-3.5 shrink-0 opacity-75" />
                  {!collapsed && <span>Smart Alerts</span>}
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/dashboard/SYS-04"
                  onClick={onCloseMobile}
                  title="SYS-04 — Reports & Export"
                  className={({ isActive }) => linkClass(isActive)}
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 shrink-0 opacity-75" />
                  {!collapsed && <span>Reports &amp; Exports</span>}
                </NavLink>
              </li>
            </ul>
          </div>
        </div>
      </aside>
    </>
  )
}
