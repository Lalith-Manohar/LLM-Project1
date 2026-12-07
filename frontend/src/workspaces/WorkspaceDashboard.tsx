import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Calendar, Layers } from 'lucide-react'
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

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="info">{workspace.label}</StatusBadge>
              <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                <Calendar className="h-3.5 w-3.5" />
                {todayLabel}
              </span>
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Welcome to {workspace.label}
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300">{workspace.shortDescription}</p>
          </div>
          <div className="text-xs text-slate-500 dark:text-slate-400">
            {visibleTabs.length} workflows available in this workspace
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Products</div><div className="text-lg font-semibold">{overview.productsTotal ?? '—'}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Suppliers</div><div className="text-lg font-semibold">{overview.suppliersTotal ?? '—'}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Customers</div><div className="text-lg font-semibold">{overview.customersTotal ?? '—'}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Orders</div><div className="text-lg font-semibold">{overview.ordersTotal ?? '—'}</div></CardContent></Card>
        <Card><CardContent className="p-3"><div className="text-xs text-slate-500">Net Sales (INR)</div><div className="text-lg font-semibold">{overview.netRevenueInr !== null ? `INR ${overview.netRevenueInr}` : '—'}</div></CardContent></Card>
      </div>

      <section aria-label="Quick-access modules" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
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
              <Link key={tab.id} to={`/dashboard/tab/${tab.id}`} className="group block focus:outline-none">
                <Card className="h-full transition-colors group-hover:border-blue-400 dark:group-hover:border-blue-500">
                  <CardHeader className="flex flex-row items-center justify-between border-b-0 pb-2">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400">
                        <Layers className="h-4 w-4" />
                      </div>
                      <span className="font-mono text-xs font-semibold text-teal-700 dark:text-teal-400">
                        {tabMods.map((m) => m.id).join(' · ')}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center justify-end gap-1.5">
                      {tabMods.map((mod) => (
                        <StatusBadge
                          key={mod.id}
                          variant={
                            ({
                              completed: 'success',
                              partial: 'warning',
                              foundation: 'info',
                              placeholder: 'neutral',
                            } as Record<ModuleStatus, 'success' | 'warning' | 'info' | 'neutral'>)[mod.status]
                          }
                        >
                          {mod.id}: {getModuleStatusLabel(mod.status)}
                        </StatusBadge>
                      ))}
                      <ArrowRight className="h-4 w-4 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:text-blue-600 dark:group-hover:text-blue-400" />
                    </div>
                  </CardHeader>
                  <CardContent className="pt-0">
                    <CardTitle className="text-sm">{tab.name}</CardTitle>
                    <CardDescription className="mt-1 text-xs">{tab.description}</CardDescription>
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
