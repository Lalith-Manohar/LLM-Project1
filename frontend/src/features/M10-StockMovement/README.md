# M10 — Stock Movement Tracking

- **Module ID & Official Name:** `M10` — Stock Movement Tracking
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 3 (Inventory & Procurement)

## Purpose
Provide a read-only, immutable audit ledger of all physical inventory delta movements (`inventory_movements`).

## Main Responsibilities & Boundaries
- Display physical stock movements (receipts, fulfilments, fulfilment reversals, excess-stock returns, approved adjustments) with timestamps and references.
- Must **not** mutate ledger rows or duplicate live inventory ownership (`M09`).

## Related Modules & Dependencies
- **Records movements from:** `M05` (Order Management), `M09` (Inventory Control), `M11` (Purchase Planning Simulator), and `M16` (Return Intelligence).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Visible

## Current Implementation

The existing stock-movement implementation is registered as completed and is exposed under Inventory & Movements.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
