# M05 — Order Management

- **Module ID & Official Name:** `M05` — Order Management
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 1 (Retail Foundation)

## Purpose
Manage customer orders from draft creation through confirmation (reserving available stock), partial/full fulfilment (`DDR-05`), and cancellation.

## Main Responsibilities & Boundaries
- Support order drafting, confirmation (which reserves `Available Stock`), partial/full fulfilment batches, and controlled cancellation.
- Keep **Orders (`M05`)** distinct from **Realized Sales (`M04`)** and **Shipments (`M18`)**.
- Deduct physical inventory only on actual fulfilment, never on draft creation.

## Related Modules & Dependencies
- **Depends on:** `M01` (Product Management) and `M03` (Customer Management).
- **Integrates with:** `M09` (Inventory Control), `M04` (Sales Management), `M16` (Return Intelligence), `M17` (Billing & Finance), and `M18` (Shipping & Delivery).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Finance Staff`: Visible
- `Purchase Manager`: Hidden

## Current Implementation

The existing order workflow is integrated into Sales & Orders. Sales-order contextual navigation is available; Inventory & Movements remains a separate destination.

The module registry status describes the current module classification; it does not mean every target feature in the Technical Blueprint is complete. Workspace visibility is frontend navigation context, not backend authentication/RBAC.
