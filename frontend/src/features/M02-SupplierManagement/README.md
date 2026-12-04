# M02 — Supplier Management

- **Module ID & Official Name:** `M02` — Supplier Management
- **Implementation Status:** `Partial` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 1 (Retail Foundation)

## Purpose
Manage vendor directory profiles, `supplier_products` mappings (`DDR-07`), and hierarchical supplier lead times (`DDR-01`).

## Main Responsibilities & Boundaries
- Maintain supplier contact details, active/preferred status, and supplier-product terms.
- Provide verified product-level and supplier-level lead times without inventing missing lead times (`DDR-01`).
- Does **not** draft Purchase Orders (`M11`) or automatically dispatch orders to suppliers (`EXCL-03`).

## Related Modules & Dependencies
- **Depends on:** `M01` (Product Management).
- **Consumed by:** `M11` (Purchase Planning Simulator) and `M14` (Predictive Planner) for lead-time resolution.

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Hidden

## Current Implementation

Supplier API routes are registered under `/api/v1/suppliers` (7 OpenAPI paths in the release check). Optional supplier fields can be explicitly cleared; omitted fields are preserved. Supplier contextual navigation is available. M02 is shared by two consolidated tabs, not duplicated.

The module registry status describes the current module classification; it does not mean every target feature in the Technical Blueprint is complete. Workspace visibility is frontend navigation context, not backend authentication/RBAC.
