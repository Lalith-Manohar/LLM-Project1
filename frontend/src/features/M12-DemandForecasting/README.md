# M12 — Demand Forecasting

- **Module ID & Official Name:** `M12` — Demand Forecasting
- **Implementation Status:** `Completed` (registry status in `frontend/src/utils/modules.ts`)
- **Provisional Developer Ownership:** Developer 2 (Business Intelligence & Predictive)

## Purpose
Provide multi-horizon ML demand forecasting (`7`, `15`, `30`, `90` days) from pre-trained models and future operational B2B demand pipelines (`DDR-06`).

## Main Responsibilities & Boundaries
- **Distinct from `M14`:** `M12` generates and displays **demand forecasts** (predicted unit demand over `7/15/30/90` days, non-negative $\hat{y} \ge 0$, plus model metrics/info). It does **not** calculate supplier lead-time stockout risk or replenishment quantities (`M14`).
- Never trigger ML retraining inside HTTP requests.

## Related Modules & Dependencies
- **Depends on:** `M01` (Product Management) and historical/operational demand streams.
- **Feeds:** `M14` (Predictive Planner) and `M11` (Purchase Planning Simulator).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Visible

## Current Implementation

The existing forecasting implementation is registered as completed and is exposed in Forecasting & Planning. It remains distinct from the M14 planning workflow.

The registry status is the source of truth for the current UI classification. Target requirements in the Blueprint remain specifications, not evidence of implementation.
