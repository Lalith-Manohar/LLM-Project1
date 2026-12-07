import { useEffect, useRef, useState } from 'react'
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

/**
 * Contextual cross-module navigation menu preserving entity identity and `returnTo`
 * breadcrumbs across M01–M18 according to the active workspace's permissions.
 */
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
  const containerRef = useRef<HTMLDivElement>(null)

  const destinations = getContextualDestinations(entityType, activeWorkspace)

  useEffect(() => {
    if (!open) return
    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', handlePointerDown)
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  if (destinations.length === 0) return null

  const currentPath = `${location.pathname}${location.search}`

  return (
    <div ref={containerRef} className={cn('relative inline-block text-left', className)}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center gap-1.5 rounded-md border border-zinc-300/90 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 shadow-card transition-colors hover:bg-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-[#2c2f38] dark:bg-[#141519] dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
      >
        <span>Related Modules</span>
        <ChevronDown className={cn('h-3.5 w-3.5 transition-transform duration-150', open && 'rotate-180')} />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Related modules"
          className="nx-dropdown-in absolute right-0 z-50 mt-1.5 w-64 rounded-lg border border-zinc-200/90 bg-white py-1 shadow-dropdown dark:border-[#23252c] dark:bg-[#141519]"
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
              className="flex w-full items-center justify-between px-3 py-1.5 text-left text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 focus-visible:bg-zinc-100 focus-visible:outline-none dark:text-zinc-200 dark:hover:bg-[#1b1d22] dark:focus-visible:bg-[#1b1d22]"
            >
              <span>{dest.label}</span>
              <ExternalLink className="h-3 w-3 text-zinc-400" />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
