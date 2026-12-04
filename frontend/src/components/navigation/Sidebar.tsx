import { useEffect, useState } from 'react'
import { NavLink, useParams } from 'react-router-dom'
import {
  Bell,
  ChevronDown,
  ChevronRight,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  Layers,
  PanelLeftClose,
  PanelLeftOpen,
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
      'flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors',
      collapsed && 'justify-center px-2',
      isActive
        ? 'bg-blue-600/20 font-medium text-teal-300 ring-1 ring-inset ring-blue-500/40'
        : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
    )

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Sidebar navigation"
        data-collapsed={collapsed ? 'true' : 'false'}
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-800 bg-[#0f172a] text-slate-100 transition-all dark:bg-[#090f1d]',
          'lg:static lg:z-auto lg:translate-x-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full',
          collapsed ? 'w-16' : 'w-72'
        )}
      >
        <div className="flex items-center justify-between border-b border-slate-800 px-3 py-3">
          {!collapsed && (
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Navigation ({visibleTabs.length})
            </span>
          )}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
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
              className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-2.5 py-4">
          <NavLink
            to="/dashboard"
            end
            onClick={onCloseMobile}
            title="Dashboard"
            className={({ isActive }) => linkClass(isActive)}
          >
            <LayoutDashboard className="h-4 w-4 shrink-0" />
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
                      className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
                    >
                      <span>{shortGroup}</span>
                      {isExpanded ? (
                        <ChevronDown className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}

                  {isExpanded && (
                    <ul className="mt-1 space-y-0.5">
                      {groupTabs.map((tab) => {
                        const tabMods = getTabModulesForWorkspace(tab.id, activeWorkspace)
                        const modCodeSummary = tabMods.map((m) => m.id).join('+')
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
                                  <Layers className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                                  <span className="flex-1 truncate">{tab.name}</span>
                                  <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-300">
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

          <div className="border-t border-slate-800 pt-3">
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
                    <Users className="h-4 w-4 shrink-0" />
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
                  <History className="h-4 w-4 shrink-0" />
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
                  <Bell className="h-4 w-4 shrink-0" />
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
                  <FileSpreadsheet className="h-4 w-4 shrink-0" />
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
