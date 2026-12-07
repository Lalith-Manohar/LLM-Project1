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
  'forecasting-planner': Sparkles,
  'price-anomalies': AlertTriangle,
  'returns-finance-shipping': Truck,
  'billing-finance': Receipt,
  'shipping-delivery': Activity,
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
      'relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500',
      collapsed && 'justify-center px-2',
      isActive
        ? 'bg-blue-600/20 font-medium text-white ring-1 ring-inset ring-blue-500/40 before:absolute before:left-0 before:top-1.5 before:bottom-1.5 before:w-0.5 before:rounded-full before:bg-teal-400'
        : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
    )

  return (
    <>
      {mobileOpen && (
        <div
          className="nx-backdrop-in fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-[1px] lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Sidebar navigation"
        data-collapsed={collapsed ? 'true' : 'false'}
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-800/90 bg-[#0b1120] text-slate-100 transition-[width,transform] duration-200 ease-out dark:bg-[#070c17]',
          'lg:static lg:z-auto lg:translate-x-0 lg:visible lg:pointer-events-auto',
          mobileOpen ? 'visible translate-x-0 pointer-events-auto' : 'invisible -translate-x-full pointer-events-none',
          collapsed ? 'w-[68px]' : 'w-64'
        )}
      >
        <div className="flex items-center justify-between border-b border-slate-800/90 px-3 py-3">
          {!collapsed && (
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Navigation ({visibleTabs.length})
            </span>
          )}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 lg:inline-flex"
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
              className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="nx-scrollbar flex-1 space-y-4 overflow-y-auto px-2.5 py-4">
          <NavLink
            to="/dashboard"
            end
            onClick={onCloseMobile}
            title="Dashboard"
            className={({ isActive }) => linkClass(isActive)}
          >
            <LayoutDashboard className="h-4 w-4 shrink-0 text-teal-400" />
            {!collapsed && <span>Dashboard</span>}
          </NavLink>

          <div className="space-y-3">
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
                      className="flex w-full items-center justify-between rounded-lg px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400 transition-colors hover:bg-slate-800/60 hover:text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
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
                        const TabIcon = TAB_ICONS[tab.id] ?? Layers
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
                                  <TabIcon className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                                  <span className="flex-1 truncate">{tab.name}</span>
                                  <span className="shrink-0 rounded bg-slate-800/90 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-300">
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

          <div className="border-t border-slate-800/90 pt-3">
            {!collapsed && (
              <div className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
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
                    <Users className="h-4 w-4 shrink-0 text-slate-400" />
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
                  <History className="h-4 w-4 shrink-0 text-slate-400" />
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
                  <Bell className="h-4 w-4 shrink-0 text-slate-400" />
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
                  <FileSpreadsheet className="h-4 w-4 shrink-0 text-slate-400" />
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
