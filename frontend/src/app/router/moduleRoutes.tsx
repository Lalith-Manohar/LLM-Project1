import type { ComponentType } from 'react'
import { M01Page } from '@/features/M01-ProductManagement/M01Page'
import { M02Page } from '@/features/M02-SupplierManagement/M02Page'
import { M03Page } from '@/features/M03-CustomerManagement/M03Page'
import { M04Page } from '@/features/M04-SalesManagement/M04Page'
import { M05Page } from '@/features/M05-OrderManagement/M05Page'
import { BusinessIntelligenceView } from '@/features/M06-BusinessIntelligence'
import { M07Page } from '@/features/M07-SeasonalDemand/M07Page'
import { ProductLifecycleView } from '@/features/M08-ProductLifecycle'
import { M09Page } from '@/features/M09-InventoryControl/M09Page'
import { M10Page } from '@/features/M10-StockMovement/M10Page'
import { M11Page } from '@/features/M11-PurchasePlanning/M11Page'
import { M12Page } from '@/features/M12-DemandForecasting/M12Page'
import { M13Page } from '@/features/M13-PriceRevenue/M13Page'
import { M14Page } from '@/features/M14-PredictivePlanner/M14Page'
import { M15Page } from '@/features/M15-AnomalyDetection/M15Page'
import { M16Page } from '@/features/M16-ReturnIntelligence/M16Page'
import { M17Page } from '@/features/M17-BillingFinance/M17Page'
import { M18Page } from '@/features/M18-ShippingDelivery/M18Page'
import type { CoreModuleId } from '@/types/workspace'

export const MODULE_PAGES: Record<CoreModuleId, ComponentType> = {
  M01: M01Page,
  M02: M02Page,
  M03: M03Page,
  M04: M04Page,
  M05: M05Page,
  M06: BusinessIntelligenceView,
  M07: M07Page,
  M08: ProductLifecycleView,
  M09: M09Page,
  M10: M10Page,
  M11: M11Page,
  M12: M12Page,
  M13: M13Page,
  M14: M14Page,
  M15: M15Page,
  M16: M16Page,
  M17: M17Page,
  M18: M18Page,
}
