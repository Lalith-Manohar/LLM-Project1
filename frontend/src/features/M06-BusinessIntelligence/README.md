# M06 — Business Intelligence

- **Module ID & Official Name:** `M06` — Business Intelligence
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 2 (Business Intelligence & Predictive)

## Purpose
Provide executive and operational analytics views: time-series sales trends, country breakdowns, and SKU rankings.

## Main Responsibilities & Boundaries
- Render analytical charts and rankings while strictly separating historical `GBP` UCI analytics from live `INR` operational sales.
- Remain read-only analytics; does **not** perform automated price cuts (`EXCL-04`) or forecast inference (`M12`).

## Related Modules & Dependencies
- **Draws from:** `M01` (Product Management), `M04` (Sales Management), and UCI historical sales data.
- **Complements:** `M07` (Seasonal Demand Calendar) and `M13` (Price & Revenue Intelligence).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Visible

## Current Implementation

The existing Business Intelligence module is registered as completed and exposed in Business Insights. Keep historical GBP analytics distinct from operational INR records.

The module registry status describes the current module classification; it does not mean every target feature in the Technical Blueprint is complete. Workspace visibility is frontend navigation context, not backend authentication/RBAC.
