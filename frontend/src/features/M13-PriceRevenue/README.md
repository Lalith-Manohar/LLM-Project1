# M13 — Price & Revenue Intelligence

- **Module ID & Official Name:** `M13` — Price & Revenue Intelligence
- **Implementation Status:** `Placeholder` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 2 (Business Intelligence & Predictive)

## Purpose
Provide read-only observational analytics on unit price distributions, price-vs-quantity relationships, and SKU revenue contributions.

## Main Responsibilities & Boundaries
- Present observational price and revenue analytics strictly separated by currency (`GBP` historical UCI vs. `INR` operational).
- Must **not** perform autonomous price markdowns or causal price-elasticity claims (`EXCL-04`).

## Related Modules & Dependencies
- **Draws from:** `M01` (Product Management), `M04` (Sales Management), and `M06` (Business Intelligence).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Visible
- `Inventory Staff`: Hidden

## Current Implementation

M13 remains a placeholder in the current registry. It is listed in Business Insights but no completed M13 UI/API implementation is claimed.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
