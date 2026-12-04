import { useSearchParams } from 'react-router-dom'
import { MODULE_PAGES } from '@/app/router/moduleRoutes'
import { StatusBadge } from '@/components/shared'
import { EntityContextBanner } from '@/components/shared/EntityContextBanner'
import type { ConsolidatedTabDefinition, CoreModuleDefinition, ModuleStatus } from '@/types/workspace'
import { cn } from '@/utils/cn'
import { parseEntityContext } from '@/utils/contextualNavigation'
import { getModuleStatusLabel } from '@/utils/modules'

interface ConsolidatedTabPageProps {
  tab: ConsolidatedTabDefinition
  allowedModules: CoreModuleDefinition[]
}

const STATUS_VARIANTS: Record<ModuleStatus, 'success' | 'warning' | 'info' | 'neutral'> = {
  completed: 'success',
  partial: 'warning',
  foundation: 'info',
  placeholder: 'neutral',
}

export function ConsolidatedTabPage({ tab, allowedModules }: ConsolidatedTabPageProps) {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedModuleId = searchParams.get('module')
  const activeModule =
    allowedModules.find((m) => m.id === requestedModuleId) ?? allowedModules[0]
  const entityContext = parseEntityContext(searchParams)

  const handleSelectModule = (nextModuleId: string) => {
    const next = new URLSearchParams(searchParams)
    next.set('module', nextModuleId)
    setSearchParams(next)
  }

  const ActivePage = MODULE_PAGES[activeModule.id]

  return (
    <div className="space-y-4">
      {allowedModules.length > 1 && (
        <div className="border-b border-slate-200 pb-3 dark:border-slate-800">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                {tab.name}
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">{tab.description}</p>
            </div>
          </div>
          <div
            role="tablist"
            aria-label={`${tab.name} modules`}
            className="flex flex-wrap gap-2"
          >
            {allowedModules.map((mod) => {
              const selected = mod.id === activeModule.id
              return (
                <button
                  key={mod.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => handleSelectModule(mod.id)}
                  className={cn(
                    'inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors',
                    selected
                      ? 'border-blue-600 bg-blue-50 text-blue-700 dark:border-blue-500 dark:bg-blue-950/60 dark:text-blue-300'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
                  )}
                >
                  <span className="font-mono font-semibold">{mod.id}</span>
                  <span>{mod.name}</span>
                  <StatusBadge variant={STATUS_VARIANTS[mod.status]}>
                    {getModuleStatusLabel(mod.status)}
                  </StatusBadge>
                </button>
              )
            })}
          </div>
        </div>
      )}

      {entityContext && (
        <EntityContextBanner context={entityContext} activeModule={activeModule} />
      )}

      <ActivePage />
    </div>
  )
}
