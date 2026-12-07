# M15 — Anomaly Detection

- **Module ID & Official Name:** `M15` — Anomaly Detection
- **Implementation Status:** `Implemented` *(API routes + `M15Page.tsx` UI + unit/frontend tests implemented; `anomaly_events` starts empty until a scan is run)*
- **Provisional Developer Ownership:** Developer 2 (Business Intelligence & Predictive)

## Purpose
Detect and surface statistical and rule-based anomaly events across demand spikes, returns, inventory variances, and Purchase Orders (`DDR-08`).

## Main Responsibilities & Boundaries
- Compute/inspect domain anomaly events and severity classifications.
- Keep anomaly detection logic distinct from **`SYS-03` Smart Alerts**, which handles cross-module alert presentation and unresolved duplicate suppression.

## Related Modules & Dependencies
- **Monitors:** `M04`/`M05` (demand/sales), `M09` (inventory), `M11` (POs), and `M16` (returns).
- **Publishes to:** `SYS-03` (Smart Alerts).

## Workspace Visibility (`modules.ts`)
- `Store Manager (Admin)`: Visible
- `Inventory Staff`: Visible
- `Purchase Manager`: Visible
- `Finance Staff`: Visible

## Known Backend / API Integration Status
- Implemented in `backend/app/api/routes/anomalies.py` (`GET /api/v1/intelligence/anomalies`, `POST /api/v1/intelligence/anomalies/scan`, `GET/PUT /api/v1/settings/anomalies`, `POST /api/v1/settings/anomalies/reset`) and `frontend/src/features/M15-AnomalyDetection/M15Page.tsx`.
- Operational database tables (`anomaly_events`, `operational_settings`) start empty (`0` rows) on a fresh installation until an anomaly scan or settings update is executed.
