# M11 — Purchase Planning Simulator

- **Module ID & Official Name:** `M11` — Purchase Planning Simulator
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 3 (Inventory & Procurement)

## Purpose
Support stateless replenishment what-if simulations, Purchase Order (PO) drafting, tiered dual-control approvals (`DDR-09`), and partial/full goods receipts.

## Main Responsibilities & Boundaries
- Keep stateless simulations distinct from persisted `draft`, `submitted`, `approved`, and `received` POs.
- Enforce mandatory human approval (`EXCL-03`, `DDR-09`); zero automatic supplier email/API dispatch.
- Post-approval edits invalidate prior approval; only `approved`/`partially_received` POs contribute to `Incoming Stock` (`DDR-02`).

## Related Modules & Dependencies
- **Depends on:** `M01` (Product Management), `M02` (Supplier Management), `M09` (Inventory Control), `M12` (Demand Forecasting), and `M14` (Predictive Planner).
- **Updates:** `M09`/`M10` on goods receipt.

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Hidden

## Current Implementation

The existing purchase-planning implementation is registered as completed and is exposed under Procurement & Planning. Supplier and purchase-order contextual navigation are available.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
