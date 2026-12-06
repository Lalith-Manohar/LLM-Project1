import { useState } from 'react'
import { ChevronDown, ExternalLink } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { cn } from '@/utils/cn'
import {
  buildContextualUrl,
  getContextualDestinations,
  type EntityType,
} from '@/utils/contextualNavigation'

interface RelatedModulesMenuProps {
  entityType: EntityType
  entityId: string | number
  sku?: string
  className?: string
}

export function RelatedModulesMenu({
  entityType,
  entityId,
  sku,
  className,
}: RelatedModulesMenuProps) {
  const { activeWorkspace } = useWorkspace()
  const location = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  const destinations = getContextualDestinations(entityType, activeWorkspace)
  if (destinations.length === 0) return null

  const currentPath = `${location.pathname}${location.search}`

  return (
    <div className={cn('relative inline-block text-left', className)}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
      >
        <span>Related Modules</span>
        <ChevronDown className="h-3.5 w-3.5" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Related modules"
          className="absolute right-0 z-50 mt-1 w-64 rounded-md border border-slate-200 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-900"
        >
          {destinations.map((dest) => (
            <button
              key={`${dest.tabId}-${dest.moduleId}`}
              type="button"
              role="menuitem"
              onClick={() => {
                setOpen(false)
                navigate(
                  buildContextualUrl({
                    tabId: dest.tabId,
                    moduleId: dest.moduleId,
                    entityType,
                    entityId,
                    sku,
                    returnTo: currentPath,
                  })
                )
              }}
              className="flex w-full items-center justify-between px-3 py-1.5 text-left text-xs text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <span>{dest.label}</span>
              <ExternalLink className="h-3 w-3 text-slate-400" />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
