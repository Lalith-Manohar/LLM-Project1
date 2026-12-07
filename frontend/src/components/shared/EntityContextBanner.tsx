import { useEffect, useState } from 'react'
import { ArrowLeft, Info, X } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { StatusBadge } from '@/components/shared/StatusBadge'
import { RelatedModulesMenu } from '@/components/shared/RelatedModulesMenu'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { apiClient, ApiError } from '@/services/api/client'
import type { CoreModuleDefinition } from '@/types/workspace'
import {
  buildClearedContextUrl,
  ENTITY_LABELS,
  type EntityType,
  type ParsedEntityContext,
} from '@/utils/contextualNavigation'

interface EntityContextBannerProps {
  context: ParsedEntityContext
  activeModule: CoreModuleDefinition
}

function getPreviewEndpoint(entityType: EntityType, entityId: string, moduleId: string): string {
  if (entityType === 'product') {
    if (moduleId === 'M09') return `/api/v1/inventory/${entityId}`
    if (moduleId === 'M02') return `/api/v1/suppliers/lead-time/${entityId}`
    return `/api/v1/products/${entityId}`
  }
  if (entityType === 'supplier') return `/api/v1/suppliers/${entityId}`
  if (entityType === 'customer') return `/api/v1/customers/${entityId}`
  if (entityType === 'order') return `/api/v1/orders/${entityId}`
  return `/api/v1/purchase-orders/${entityId}`
}

export function EntityContextBanner({ context, activeModule }: EntityContextBannerProps) {
  const { activeWorkspace } = useWorkspace()
  const navigate = useNavigate()
  const location = useLocation()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null)

  useEffect(() => {
    setPreview(null)
    setError(null)
  }, [context.entityType, context.entityId, activeModule.id, activeWorkspace])

  const handleClearContext = () => {
    navigate(buildClearedContextUrl(location.pathname, new URLSearchParams(location.search)))
  }

  if (!context.valid || !context.entityType || !context.entityId) {
    return (
      <div
        role="status"
        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
      >
        <span>Invalid or incomplete entity context in URL parameters. Showing standard module view.</span>
        <button
          type="button"
          onClick={handleClearContext}
          className="inline-flex items-center gap-1 rounded border border-amber-400 bg-white px-2.5 py-1 font-medium text-amber-900 hover:bg-amber-100 dark:border-amber-700 dark:bg-slate-900 dark:text-amber-200"
        >
          <X className="h-3.5 w-3.5" />
          <span>Clear Context</span>
        </button>
      </div>
    )
  }

  const isPlaceholder = activeModule.status === 'placeholder'

  const handleLoadPreview = async () => {
    if (isPlaceholder) return
    setLoading(true)
    setError(null)
    try {
      const endpoint = getPreviewEndpoint(context.entityType!, context.entityId!, activeModule.id)
      const data = await apiClient.get<Record<string, unknown>>(endpoint, {
        headers: { 'X-NEXORA-Workspace': activeWorkspace },
      })
      setPreview(data)
    } catch (err) {
      if (err instanceof ApiError) {
        setError(typeof err.detail === 'string' ? err.detail : err.message)
      } else {
        setError(err instanceof Error ? err.message : 'Failed to load context details.')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleReturn = () => {
    if (context.returnTo) {
      navigate(context.returnTo)
    } else {
      navigate(-1)
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-indigo-200/90 border-l-4 border-l-indigo-600 bg-indigo-50/50 px-3.5 py-2.5 text-xs shadow-card dark:border-indigo-500/30 dark:border-l-indigo-400 dark:bg-indigo-950/20">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge variant="info">
            {ENTITY_LABELS[context.entityType]} #{context.entityId}
          </StatusBadge>
          {context.sku && (
            <StatusBadge variant="neutral">
              SKU: {context.sku}
            </StatusBadge>
          )}
          {isPlaceholder ? (
            <span className="inline-flex items-center gap-1 text-zinc-600 dark:text-zinc-300">
              <Info className="h-3.5 w-3.5" />
              Placeholder module — contextual preview API is not yet implemented.
            </span>
          ) : (
            <button
              type="button"
              onClick={() => void handleLoadPreview()}
              disabled={loading}
              className="rounded-md border border-indigo-300/90 bg-white px-2.5 py-1 font-medium text-indigo-700 shadow-card transition-colors hover:bg-indigo-50 disabled:opacity-50 dark:border-indigo-500/40 dark:bg-[#141519] dark:text-indigo-300 dark:hover:bg-[#1b1d22]"
            >
              {loading ? 'Loading...' : 'Load Context Details'}
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <RelatedModulesMenu
            entityType={context.entityType}
            entityId={context.entityId}
            sku={context.sku ?? (typeof preview?.stock_code === 'string' ? preview.stock_code : undefined)}
          />
          <button
            type="button"
            onClick={handleClearContext}
            className="inline-flex items-center gap-1 rounded-md border border-zinc-300/90 bg-white px-2.5 py-1 font-medium text-zinc-700 shadow-card transition-colors hover:bg-zinc-50 dark:border-[#2c2f38] dark:bg-[#141519] dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
          >
            <X className="h-3.5 w-3.5" />
            <span>Clear Context</span>
          </button>
          <button
            type="button"
            onClick={handleReturn}
            className="inline-flex items-center gap-1 rounded-md border border-zinc-300/90 bg-white px-2.5 py-1 font-medium text-zinc-700 shadow-card transition-colors hover:bg-zinc-50 dark:border-[#2c2f38] dark:bg-[#141519] dark:text-zinc-200 dark:hover:bg-[#1b1d22]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Return to previous workflow</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-red-700 dark:border-red-800 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      )}

      {preview && (
        <div className="rounded border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
          <span className="font-semibold">Loaded Snapshot: </span>
          <span className="font-mono">
            {String(
              preview.stock_code ??
                preview.supplier_name ??
                preview.customer_name ??
                preview.order_number ??
                preview.po_number ??
                `ID #${context.entityId}`
            )}
          </span>
          {preview.lead_time_days !== undefined && (
            <span className="ml-2">
              · Lead Time: {preview.lead_time_days === null ? 'UNAVAILABLE' : `${preview.lead_time_days}d`}
            </span>
          )}
          {preview.available_stock !== undefined && (
            <span className="ml-2">· Available: {String(preview.available_stock)}</span>
          )}
          {preview.order_status !== undefined && (
            <span className="ml-2">· Status: {String(preview.order_status)}</span>
          )}
        </div>
      )}
    </div>
  )
}
