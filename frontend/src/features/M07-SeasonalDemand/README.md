# M07 — Seasonal Demand Calendar

- **Module ID & Official Name:** `M07` — Seasonal Demand Calendar
- **Implementation Status:** `Placeholder` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 2 (Business Intelligence & Predictive)

## Purpose
Visualize monthly and day-of-week clean demand intensity calendars to highlight recurring seasonal patterns.

## Main Responsibilities & Boundaries
- Present clean positive-demand calendar heatmaps and day-of-week/monthly concentration views.
- Does **not** generate ML horizon forecasts (`M12`) or replenishment orders (`M11`).

## Related Modules & Dependencies
- **Complements:** `M06` (Business Intelligence) and `M12` (Demand Forecasting).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Hidden

## Current Implementation

M07 currently renders `ModulePlaceholder`; there is no implemented seasonal-demand contextual preview API. It is shown under Seasonality & Lifecycle, but remains a placeholder.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
