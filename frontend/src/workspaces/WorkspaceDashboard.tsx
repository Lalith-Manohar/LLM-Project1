import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Bell,
  Calendar,
  Database,
  FileSpreadsheet,
  History,
  IndianRupee,
  Layers,
  Package,
  ShieldCheck,
  ShoppingCart,
  Truck,
  Users,
} from 'lucide-react'
import { StatusBadge } from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { alertsApi } from '@/services/alertsApi'
import { apiClient } from '@/services/api/client'
import type { AlertItem } from '@/types/sys03'
import type { ModuleStatus } from '@/types/workspace'
import {
  getModuleStatusLabel,
  getTabModulesForWorkspace,
  getVisibleConsolidatedTabs,
  getWorkspaceById,
} from '@/utils/modules'

interface LiveOverview {
  productsTotal: number | null
  suppliersTotal: number | null
  customersTotal: number | null
  ordersTotal: number | null
  netRevenueInr: string | null
  dbReady: boolean | null
}

const STATUS_BADGE_VARIANT: Record<ModuleStatus, 'success' | 'warning' | 'info' | 'neutral'> = {
  completed: 'success',
  partial: 'warning',
  foundation: 'info',
  placeholder: 'neutral',
}

/**
 * Unified `/dashboard` overview composition:
 * 1. Linear-style unboxed workspace header band
 * 2. Connected 5-cell live metric strip (fetched from real backend endpoints)
 * 3. Asymmetric 12-column operations grid (Quick-Access Modules + Live Operational Pulse)
 */
export function WorkspaceDashboard() {
  const { activeWorkspace } = useWorkspace()
  const workspace = getWorkspaceById(activeWorkspace)
  const visibleTabs = getVisibleConsolidatedTabs(activeWorkspace)
  const [overview, setOverview] = useState<LiveOverview>({
    productsTotal: null,
    suppliersTotal: null,
    customersTotal: null,
    ordersTotal: null,
    netRevenueInr: null,
    dbReady: null,
  })
  const [alerts, setAlerts] = useState<AlertItem[]>([])
  const [activeAlertCount, setActiveAlertCount] = useState<number>(0)

  useEffect(() => {
    let active = true
    const headers = { 'X-NEXORA-Workspace': activeWorkspace }
    Promise.allSettled([
      apiClient.get<{ total: number }>('/api/v1/products?page=1&page_size=1', { headers }),
      apiClient.get<{ total: number }>('/api/v1/suppliers?page=1&page_size=1', { headers }),
      apiClient.get<{ total: number }>('/api/v1/customers?page=1&page_size=1', { headers }),
      apiClient.get<{ total: number }>('/api/v1/orders?page=1&page_size=1', { headers }),
      apiClient.get<{ net_revenue: string }>('/api/v1/sales/summary?source_origin=operational', { headers }),
      apiClient.get<{ schema_ready: boolean }>('/api/v1/setup/status'),
      alertsApi.listAlerts({ alert_status: 'active', limit: 5 }, activeWorkspace),
    ]).then(([prod, sup, cust, ord, sal, setup, alertRes]) => {
      if (!active) return
      setOverview({
        productsTotal: prod.status === 'fulfilled' && typeof prod.value?.total === 'number' ? prod.value.total : null,
        suppliersTotal: sup.status === 'fulfilled' && typeof sup.value?.total === 'number' ? sup.value.total : null,
        customersTotal: cust.status === 'fulfilled' && typeof cust.value?.total === 'number' ? cust.value.total : null,
        ordersTotal: ord.status === 'fulfilled' && typeof ord.value?.total === 'number' ? ord.value.total : null,
        netRevenueInr: sal.status === 'fulfilled' && typeof sal.value?.net_revenue === 'string' ? sal.value.net_revenue : null,
        dbReady: setup.status === 'fulfilled' && typeof setup.value?.schema_ready === 'boolean' ? setup.value.schema_ready : null,
      })
      if (alertRes.status === 'fulfilled' && alertRes.value) {
        setAlerts(Array.isArray(alertRes.value.items) ? alertRes.value.items : [])
        setActiveAlertCount(typeof alertRes.value.active_count === 'number' ? alertRes.value.active_count : 0)
      } else {
        setAlerts([])
        setActiveAlertCount(0)
      }
    })
    return () => {
      active = false
    }
  }, [activeWorkspace])

  const todayLabel = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date())

  const kpiCells = [
    {
      label: 'Products',
      value: overview.productsTotal !== null ? overview.productsTotal.toLocaleString() : '—',
      icon: Package,
    },
    {
      label: 'Suppliers',
      value: overview.suppliersTotal !== null ? overview.suppliersTotal.toLocaleString() : '—',
      icon: Truck,
    },
    {
      label: 'Customers',
      value: overview.customersTotal !== null ? overview.customersTotal.toLocaleString() : '—',
      icon: Users,
    },
    {
      label: 'Orders',
      value: overview.ordersTotal !== null ? overview.ordersTotal.toLocaleString() : '—',
      icon: ShoppingCart,
    },
    {
      label: 'Net Sales (INR)',
      value: overview.netRevenueInr !== null ? `INR ${overview.netRevenueInr}` : '—',
      icon: IndianRupee,
    },
  ]

  return (
    <div className="space-y-6">
      {/* Band 1: Unboxed Linear Workspace Header */}
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200/90 pb-5 dark:border-[#23252c] sm:flex-row sm:items-end">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge variant="info">{workspace.label}</StatusBadge>
            <span className="inline-flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
              <Calendar className="h-3.5 w-3.5" />
              {todayLabel}
            </span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
            Welcome to {workspace.label}
          </h1>
          <p className="max-w-2xl text-sm text-zinc-600 dark:text-zinc-400">{workspace.shortDescription}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span className="rounded-md border border-zinc-200/90 bg-white px-2.5 py-1.5 font-medium text-zinc-600 shadow-card dark:border-[#23252c] dark:bg-[#141519] dark:text-zinc-300">
            {visibleTabs.length} workflows available in this workspace
          </span>
          <Link
            to="/setup"
            className="inline-flex items-center gap-1.5 rounded-md border border-zinc-200/90 bg-white px-2.5 py-1.5 font-medium text-indigo-600 shadow-card transition-colors hover:border-indigo-300 hover:bg-indigo-50/40 dark:border-[#23252c] dark:bg-[#141519] dark:text-indigo-400 dark:hover:border-indigo-500/40"
          >
            <Database className="h-3.5 w-3.5" />
            {overview.dbReady === false ? 'Complete MySQL Setup' : 'Database Setup'}
          </Link>
        </div>
      </div>

      {/* Band 2: Connected 5-Cell Metric Strip */}
      <div className="grid grid-cols-2 divide-y divide-zinc-200/80 overflow-hidden rounded-lg border border-zinc-200/90 bg-white shadow-card dark:divide-[#23252c] dark:border-[#23252c] dark:bg-[#141519] sm:grid-cols-3 lg:grid-cols-5 lg:divide-x lg:divide-y-0">
        {kpiCells.map((item) => {
          const KpiIcon = item.icon
          return (
            <div
              key={item.label}
              className="flex items-start justify-between gap-2 px-4 py-3.5 transition-colors hover:bg-zinc-50/80 dark:hover:bg-[#1b1d22]"
            >
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                  {item.label}
                </div>
                <div className="mt-1 text-lg font-semibold leading-tight tabular-nums text-zinc-900 dark:text-zinc-100 xl:text-xl">
                  {item.value}
                </div>
              </div>
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-zinc-200/80 bg-zinc-50 text-zinc-500 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-zinc-400">
                <KpiIcon className="h-3.5 w-3.5" />
              </span>
            </div>
          )
        })}
      </div>

      {/* Band 3: 12-Column Asymmetric Operations Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section aria-label="Quick-access modules" className="space-y-3 lg:col-span-8">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              Quick-Access Modules
            </h2>
            <span className="font-mono text-[11px] text-zinc-400 dark:text-zinc-500">
              {visibleTabs.length} active tabs
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {visibleTabs.map((tab) => {
              const tabMods = getTabModulesForWorkspace(tab.id, activeWorkspace)
              return (
                <Link
                  key={tab.id}
                  to={`/dashboard/tab/${tab.id}`}
                  className="group flex flex-col justify-between rounded-lg border border-zinc-200/90 bg-white p-4 shadow-card transition-all duration-150 hover:-translate-y-0.5 hover:border-indigo-400/80 hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-[#23252c] dark:bg-[#141519] dark:hover:border-indigo-500/70"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-zinc-200/80 bg-zinc-50 text-indigo-600 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-indigo-400">
                        <Layers className="h-3.5 w-3.5" />
                      </span>
                      <span className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                        {tabMods.map((m) => m.id).join(' · ')}
                      </span>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-zinc-400 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-indigo-600 dark:group-hover:text-indigo-400" />
                  </div>

                  <div className="mt-3">
                    <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{tab.name}</h3>
                    <p className="mt-0.5 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
                      {tab.description}
                    </p>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-zinc-100 pt-2.5 dark:border-[#23252c]">
                    {tabMods.map((mod) => (
                      <StatusBadge key={mod.id} variant={STATUS_BADGE_VARIANT[mod.status]}>
                        {mod.id}: {getModuleStatusLabel(mod.status)}
                      </StatusBadge>
                    ))}
                  </div>
                </Link>
              )
            })}
          </div>
        </section>

        <aside aria-label="Operational pulse" className="space-y-4 lg:col-span-4">
          <div className="rounded-lg border border-zinc-200/90 bg-white p-4 shadow-card dark:border-[#23252c] dark:bg-[#141519]">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Bell className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                  Active Alerts (SYS-03)
                </h2>
              </div>
              <StatusBadge variant={activeAlertCount > 0 ? 'warning' : 'success'}>
                {activeAlertCount} Active
              </StatusBadge>
            </div>

            {alerts.length === 0 ? (
              <div className="rounded-md border border-dashed border-zinc-200 bg-zinc-50/70 px-3 py-4 text-center text-xs text-zinc-500 dark:border-[#2c2f38] dark:bg-[#111215] dark:text-zinc-400">
                All monitored operational signals are nominal.
              </div>
            ) : (
              <ul className="space-y-2 text-xs">
                {alerts.map((alert) => (
                  <li
                    key={alert.id}
                    className="rounded-md border border-zinc-200/80 bg-zinc-50/60 p-2.5 dark:border-[#23252c] dark:bg-[#111215]"
                  >
                    <div className="flex items-center justify-between font-semibold">
                      <span className="text-zinc-900 dark:text-zinc-100">{alert.severity}</span>
                      <span className="font-mono text-[10px] text-zinc-500 dark:text-zinc-400">
                        {alert.source_module}
                      </span>
                    </div>
                    <p className="mt-0.5 text-zinc-600 dark:text-zinc-300">{alert.title}</p>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-3 border-t border-zinc-100 pt-2.5 dark:border-[#23252c]">
              <Link
                to="/dashboard/SYS-03"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
              >
                Open Smart Alerts Center
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          </div>

          <div className="rounded-lg border border-zinc-200/90 bg-white p-4 shadow-card dark:border-[#23252c] dark:bg-[#141519]">
            <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              System Shortcuts
            </h2>
            <div className="space-y-1">
              {activeWorkspace === 'store_manager' && (
                <Link
                  to="/dashboard/user-management"
                  className="flex items-center justify-between rounded-md px-2.5 py-2 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
                >
                  <span className="inline-flex items-center gap-2">
                    <ShieldCheck className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                    Demo User Management
                  </span>
                  <ArrowRight className="h-3 w-3 text-zinc-400" />
                </Link>
              )}
              <Link
                to="/dashboard/SYS-02"
                className="flex items-center justify-between rounded-md px-2.5 py-2 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
              >
                <span className="inline-flex items-center gap-2">
                  <History className="h-3.5 w-3.5 text-zinc-500" />
                  History &amp; Audit (SYS-02)
                </span>
                <ArrowRight className="h-3 w-3 text-zinc-400" />
              </Link>
              <Link
                to="/dashboard/SYS-04"
                className="flex items-center justify-between rounded-md px-2.5 py-2 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
              >
                <span className="inline-flex items-center gap-2">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-zinc-500" />
                  Reports &amp; Exports (SYS-04)
                </span>
                <ArrowRight className="h-3 w-3 text-zinc-400" />
              </Link>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
