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
        <div className="space-y-3 border-b border-zinc-200/90 pb-4 dark:border-[#23252c]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
                {tab.name}
              </h1>
              <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">{tab.description}</p>
            </div>
          </div>
          <div
            role="tablist"
            aria-label={`${tab.name} modules`}
            className="inline-flex flex-wrap gap-1 rounded-lg border border-zinc-200/90 bg-zinc-100/90 p-1 dark:border-[#23252c] dark:bg-[#111215]"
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
                    'inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500',
                    selected
                      ? 'bg-white text-indigo-700 shadow-card dark:bg-[#1b1d22] dark:text-indigo-300'
                      : 'text-zinc-600 hover:bg-white/60 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-[#1b1d22]/60 dark:hover:text-zinc-200'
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
