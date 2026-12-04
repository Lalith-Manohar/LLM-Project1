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
    { label: 'Seasonal Demand (M07 Planned)', tabId: 'seasonality-lifecycle', moduleId: 'M07' },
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

export function buildContextualUrl(params: {
  tabId: ConsolidatedTabId
  moduleId: CoreModuleId
  entityType: EntityType
  entityId: string | number
  returnTo?: string
}): string {
  const qs = new URLSearchParams()
  qs.set('module', params.moduleId)
  qs.set('entityType', params.entityType)
  qs.set('entityId', String(params.entityId))
  if (params.returnTo && params.returnTo.startsWith('/dashboard')) {
    qs.set('returnTo', params.returnTo)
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
  const rawReturn = searchParams.get('returnTo')
  return {
    valid: true,
    entityType: rawType as EntityType,
    entityId: trimmedId,
    returnTo: rawReturn && rawReturn.startsWith('/dashboard') ? rawReturn : undefined,
  }
}
