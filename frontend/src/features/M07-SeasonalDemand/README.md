# M07 — Seasonal Demand Calendar

- **Module ID & Official Name:** `M07` — Seasonal Demand Calendar
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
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

M07 is implemented in `M07Page.tsx` with four views: weekday demand patterns, a 12×7 month/weekday heatmap, monthly seasonal indices and surges, and period-over-period comparison.

Backend endpoints:
- `GET /api/v1/intelligence/seasonality/day-of-week`
- `GET /api/v1/intelligence/seasonality/heatmap`
- `GET /api/v1/intelligence/seasonality/monthly`
- `GET /api/v1/intelligence/seasonality/compare`

The views support source-origin, date, SKU, and category filters where applicable, show coverage/sparsity information, and include a disclaimer that historical patterns do not guarantee future recurrence. Focused tests were added in `backend/tests/test_m07_seasonality.py` and `frontend/tests/m07-seasonal-demand.test.tsx`.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
