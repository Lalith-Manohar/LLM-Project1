import { useContext } from 'react'
import { UNSAFE_LocationContext } from 'react-router-dom'
import type { ConsolidatedTabId, CoreModuleId, WorkspaceId } from '@/types/workspace'
import { CORE_MODULES } from '@/utils/modules'

export type EntityType = 'product' | 'supplier' | 'customer' | 'order' | 'purchase_order'

export interface ContextualDestination {
  label: string
  tabId: ConsolidatedTabId
  moduleId: CoreModuleId
}

export interface ParsedEntityContext {
  valid: boolean
  entityType?: EntityType
  entityId?: string
  sku?: string
  returnTo?: string
}

const VALID_ENTITY_TYPES: EntityType[] = [
  'product',
  'supplier',
  'customer',
  'order',
  'purchase_order',
]

export const ENTITY_LABELS: Record<EntityType, string> = {
  product: 'Product',
  supplier: 'Supplier',
  customer: 'Customer',
  order: 'Sales Order',
  purchase_order: 'Purchase Order',
}

/**
 * Cross-module entity context registry (`M01`–`M18`).
 * Filters target destinations by workspace permissions and builds URLs carrying
 * `entityType`, `entityId`, `sku`, and `returnTo` breadcrumbs.
 */
export const ENTITY_DESTINATIONS: Record<EntityType, ContextualDestination[]> = {
  product: [
    { label: 'Catalog & Suppliers (M01)', tabId: 'catalog-suppliers', moduleId: 'M01' },
    { label: 'Supplier Mappings (M02)', tabId: 'catalog-suppliers', moduleId: 'M02' },
    { label: 'Inventory Control (M09)', tabId: 'inventory-movements', moduleId: 'M09' },
    { label: 'Stock Movements (M10)', tabId: 'inventory-movements', moduleId: 'M10' },
    { label: 'Procurement & Planning (M11)', tabId: 'procurement-planning', moduleId: 'M11' },
    { label: 'Demand Forecasting (M12)', tabId: 'forecasting-planning', moduleId: 'M12' },
    { label: 'Predictive Planner (M14)', tabId: 'forecasting-planning', moduleId: 'M14' },
    { label: 'Product Lifecycle (M08)', tabId: 'seasonality-lifecycle', moduleId: 'M08' },
    { label: 'Seasonal Demand (M07)', tabId: 'seasonality-lifecycle', moduleId: 'M07' },
  ],
  supplier: [
    { label: 'Catalog & Suppliers (M02)', tabId: 'catalog-suppliers', moduleId: 'M02' },
    { label: 'Procurement & Planning (M11)', tabId: 'procurement-planning', moduleId: 'M11' },
  ],
  customer: [
    { label: 'Customer Orders (M05)', tabId: 'sales-orders', moduleId: 'M05' },
    { label: 'Realized Sales (M04)', tabId: 'sales-orders', moduleId: 'M04' },
    { label: 'Customer Profile (M03)', tabId: 'sales-orders', moduleId: 'M03' },
  ],
  order: [
    { label: 'Sales & Orders (M05)', tabId: 'sales-orders', moduleId: 'M05' },
    { label: 'Realized Sales (M04)', tabId: 'sales-orders', moduleId: 'M04' },
    { label: 'Customer Directory (M03)', tabId: 'sales-orders', moduleId: 'M03' },
    { label: 'Inventory & Movements (M09)', tabId: 'inventory-movements', moduleId: 'M09' },
  ],
  purchase_order: [
    { label: 'Procurement & Planning (M11)', tabId: 'procurement-planning', moduleId: 'M11' },
    { label: 'Supplier Terms (M02)', tabId: 'procurement-planning', moduleId: 'M02' },
    { label: 'Catalog & Suppliers (M01)', tabId: 'catalog-suppliers', moduleId: 'M01' },
    { label: 'Inventory & Movements (M09)', tabId: 'inventory-movements', moduleId: 'M09' },
  ],
}

export function getContextualDestinations(
  entityType: EntityType,
  workspace: WorkspaceId
): ContextualDestination[] {
  return ENTITY_DESTINATIONS[entityType].filter((dest) => {
    const mod = CORE_MODULES.find((m) => m.id === dest.moduleId)
    return mod !== undefined && mod.visibleIn.includes(workspace)
  })
}

export function sanitizeReturnTo(raw?: string | null): string | undefined {
  if (!raw) return undefined
  const trimmed = raw.trim()
  if (!trimmed.startsWith('/dashboard')) return undefined
  const qIndex = trimmed.indexOf('?')
  if (qIndex === -1) return trimmed
  const path = trimmed.slice(0, qIndex)
  const qs = new URLSearchParams(trimmed.slice(qIndex + 1))
  qs.delete('returnTo')
  const query = qs.toString()
  return query ? `${path}?${query}` : path
}

export function buildClearedContextUrl(pathname: string, searchParams: URLSearchParams): string {
  const qs = new URLSearchParams(searchParams)
  qs.delete('entityType')
  qs.delete('entityId')
  qs.delete('sku')
  qs.delete('returnTo')
  const query = qs.toString()
  return query ? `${pathname}?${query}` : pathname
}

export function buildContextualUrl(params: {
  tabId: ConsolidatedTabId
  moduleId: CoreModuleId
  entityType: EntityType
  entityId: string | number
  sku?: string
  returnTo?: string
}): string {
  const qs = new URLSearchParams()
  qs.set('module', params.moduleId)
  qs.set('entityType', params.entityType)
  qs.set('entityId', String(params.entityId))
  if (params.sku && params.sku.trim()) {
    qs.set('sku', params.sku.trim())
  }
  const cleanReturn = sanitizeReturnTo(params.returnTo)
  if (cleanReturn) {
    qs.set('returnTo', cleanReturn)
  }
  return `/dashboard/tab/${params.tabId}?${qs.toString()}`
}

export function parseEntityContext(searchParams: URLSearchParams): ParsedEntityContext | null {
  const rawType = searchParams.get('entityType')
  const rawId = searchParams.get('entityId')
  if (!rawType && !rawId) return null

  if (!rawType || !VALID_ENTITY_TYPES.includes(rawType as EntityType)) {
    return { valid: false }
  }
  const trimmedId = (rawId ?? '').trim()
  if (!/^[1-9]\d*$/.test(trimmedId)) {
    return { valid: false, entityType: rawType as EntityType }
  }
  const rawSku = searchParams.get('sku')?.trim()
  const rawReturn = sanitizeReturnTo(searchParams.get('returnTo'))
  return {
    valid: true,
    entityType: rawType as EntityType,
    entityId: trimmedId,
    sku: rawSku || undefined,
    returnTo: rawReturn,
  }
}

/**
 * Safely reads entity context from React Router's location when inside a Router,
 * returning null when a component is rendered standalone in unit tests.
 */
export function useOptionalEntityContext(): ParsedEntityContext | null {
  const locationCtx = useContext(UNSAFE_LocationContext)
  if (!locationCtx?.location?.search) return null
  return parseEntityContext(new URLSearchParams(locationCtx.location.search))
}
