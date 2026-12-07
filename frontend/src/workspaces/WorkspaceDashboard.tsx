import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Calendar,
  IndianRupee,
  Layers,
  Package,
  ShoppingCart,
  Truck,
  Users,
} from 'lucide-react'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  StatusBadge,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { apiClient } from '@/services/api/client'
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
    ]).then(([prod, sup, cust, ord, sal, setup]) => {
      if (!active) return
      setOverview({
        productsTotal: prod.status === 'fulfilled' && typeof prod.value?.total === 'number' ? prod.value.total : null,
        suppliersTotal: sup.status === 'fulfilled' && typeof sup.value?.total === 'number' ? sup.value.total : null,
        customersTotal: cust.status === 'fulfilled' && typeof cust.value?.total === 'number' ? cust.value.total : null,
        ordersTotal: ord.status === 'fulfilled' && typeof ord.value?.total === 'number' ? ord.value.total : null,
        netRevenueInr: sal.status === 'fulfilled' && typeof sal.value?.net_revenue === 'string' ? sal.value.net_revenue : null,
        dbReady: setup.status === 'fulfilled' && typeof setup.value?.schema_ready === 'boolean' ? setup.value.schema_ready : null,
      })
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

  const kpiCards = [
    {
      label: 'Products',
      value: overview.productsTotal !== null ? overview.productsTotal.toLocaleString() : '—',
      icon: Package,
      tint: 'bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400',
    },
    {
      label: 'Suppliers',
      value: overview.suppliersTotal !== null ? overview.suppliersTotal.toLocaleString() : '—',
      icon: Truck,
      tint: 'bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400',
    },
    {
      label: 'Customers',
      value: overview.customersTotal !== null ? overview.customersTotal.toLocaleString() : '—',
      icon: Users,
      tint: 'bg-teal-50 text-teal-600 dark:bg-teal-950/60 dark:text-teal-400',
    },
    {
      label: 'Orders',
      value: overview.ordersTotal !== null ? overview.ordersTotal.toLocaleString() : '—',
      icon: ShoppingCart,
      tint: 'bg-amber-50 text-amber-600 dark:bg-amber-950/60 dark:text-amber-400',
    },
    {
      label: 'Net Sales (INR)',
      value: overview.netRevenueInr !== null ? `INR ${overview.netRevenueInr}` : '—',
      icon: IndianRupee,
      tint: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-400',
    },
  ]

  return (
    <div className="space-y-6">
      <Card className="border-t-2 border-t-blue-600 dark:border-t-blue-500">
        <CardContent className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="info">{workspace.label}</StatusBadge>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <Calendar className="h-3.5 w-3.5" />
                {todayLabel}
              </span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Welcome to {workspace.label}
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300">{workspace.shortDescription}</p>
          </div>
          <div className="shrink-0 rounded-xl border border-slate-200/80 bg-slate-50/90 px-3.5 py-2 text-xs font-medium text-slate-600 dark:border-slate-800 dark:bg-slate-900/80 dark:text-slate-300">
            {visibleTabs.length} workflows available in this workspace
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-5">
        {kpiCards.map((item) => {
          const KpiIcon = item.icon
          return (
            <Card key={item.label} className="transition-shadow duration-150 hover:shadow-card-hover">
              <CardContent className="flex items-start justify-between gap-2 p-3.5">
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    {item.label}
                  </div>
                  <div className="mt-1 text-lg font-bold leading-tight tabular-nums text-slate-900 dark:text-slate-100">
                    {item.value}
                  </div>
                </div>
                <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${item.tint}`}>
                  <KpiIcon className="h-3.5 w-3.5" />
                </div>
              </CardContent>
            </Card>
          )
        })}
      </div>

      <section aria-label="Quick-access modules" className="space-y-3.5">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Quick-Access Modules
          </h2>
          <Link to="/setup" className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400">
            {overview.dbReady === false ? 'Complete MySQL Setup' : 'Database Setup'}
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visibleTabs.map((tab) => {
            const tabMods = getTabModulesForWorkspace(tab.id, activeWorkspace)
            return (
              <Link
                key={tab.id}
                to={`/dashboard/tab/${tab.id}`}
                className="group block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              >
                <Card className="flex h-full flex-col justify-between transition-all duration-150 group-hover:-translate-y-0.5 group-hover:border-blue-400/80 group-hover:shadow-card-hover dark:group-hover:border-blue-500/80">
                  <CardHeader className="border-b-0 pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 ring-1 ring-blue-200/70 dark:bg-blue-950/60 dark:text-blue-400 dark:ring-blue-800/60">
                          <Layers className="h-4 w-4" />
                        </div>
                        <span className="font-mono text-xs font-semibold text-teal-700 dark:text-teal-400">
                          {tabMods.map((m) => m.id).join(' · ')}
                        </span>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-slate-400 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-blue-600 dark:group-hover:text-blue-400" />
                    </div>
                  </CardHeader>
                  <CardContent className="flex flex-1 flex-col justify-between gap-3 pt-1">
                    <div>
                      <CardTitle className="text-sm font-semibold">{tab.name}</CardTitle>
                      <CardDescription className="mt-1 text-xs leading-relaxed">{tab.description}</CardDescription>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      {tabMods.map((mod) => (
                        <StatusBadge
                          key={mod.id}
                          variant={STATUS_BADGE_VARIANT[mod.status]}
                        >
                          {mod.id}: {getModuleStatusLabel(mod.status)}
                        </StatusBadge>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              </Link>
            )
          })}
        </div>
      </section>
    </div>
  )
}
