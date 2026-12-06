# 04 — Testing and Demonstration Preparation

## 1. How to Run Safely for a Demo
1. **Start Backend (from `backend/`):**
   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. **Start Frontend (from `frontend/`):**
   ```powershell
   npm run dev
   ```
3. **Verify Health & Readiness:**
   - Open `http://127.0.0.1:8000/docs` (Swagger UI) and `http://127.0.0.1:8000/health`.
   - Note: `/ready` reports `degraded` if MySQL 8 is not running/migrated.
4. **Never** run full UCI CSV imports or seed commands against a shared/production database during a live demo.

## 2. Recommended Demo Order & Script
1. **Page 1 (`/`) — Workspace Selection (`SYS-01`):**
   - Show the 4 workspace cards (`Store Manager (Admin)`, `Inventory Staff`, `Purchase Manager`, `Finance Staff`) and explain that workspace selection is **UI operational context**, not user login/RBAC.
   - Select **Store Manager (Admin)** to enter `/dashboard`.
2. **M12 Demand Forecasting & M14 Predictive Planner:**
   - Look up UCI SKU `84077` across `7/15/30/90`-day horizons (`ml_historical`).
   - Switch to `M14 — Predictive Planner`, switch `30d` → `90d` horizon, point out `Physical / Reserved / Available / Incoming / Projected` columns, hierarchical supplier lead time, and `UNAVAILABLE` badge when lead time is missing.
3. **M08 Product Lifecycle:**
   - Show the 5 canonical stages (`Introduction`, `Growth`, `Maturity`, `Decline`, `Discontinued`), `2011-12-09` UCI anchor note, and explain why `first_observed_sales_date` is kept distinct from `Product.created_at` and `onboarded_date`.
4. **Operational Workflow (`M09` / `M11` / `M05` / `M17` / `M18`):**
   - Demonstrate an audited stock adjustment (`M09`) and show the immutable delta in `M10`.
   - Show `M11` PO approval (`Incoming Stock`) vs draft simulation, and `M17` INR invoicing / `M18` internal split shipments.
5. **SYS-02 Audit History, SYS-03 Alerts, SYS-04 Reports:**
   - Open `SYS-02 — Centralized History & Audit` as `Store Manager` to show `audit_logs`, `audit_outbox` counts, redacted `before_values`/`after_values`, and the `coverage_notice`.
   - Switch workspace to `Inventory Staff` and show that cross-module audit access is restricted in that workspace context.

## 3. Verification Commands for Technical Evaluation
- **Frontend tests + build (`frontend/`):** `npm test -- --run` (`24 files, 86 tests passed`) and `npm run build` (`passed`).
- **Focused SQLite backend regression gate:**
  `python -m pytest backend/tests/test_sys02_audit_api.py backend/tests/test_stage_b1_6_sys02_audit_and_worker.py backend/tests/test_stage_m09_sys02_m01_integration.py backend/tests/test_stage_b1_seeds.py backend/tests/test_stage_b2_seeds.py backend/tests/test_stage_b3_seeds.py backend/tests/test_stage_b4_uci_import.py -v` (`16 passed`).

## 4. Disclosure Boundaries (Do NOT Overclaim)
- **Do NOT claim** `X-NEXORA-Workspace` is production authentication or security enforcement.
- **Do NOT claim** live MySQL 8 `FOR UPDATE`, `SKIP LOCKED`, `GET_LOCK`, or full UCI DB import has been executed against MySQL (`MySQL80` was stopped during verification).
- **Do NOT claim** the full 405-test backend suite was rerun after the `alembic/env.py` logging fix.

See also: [05 — Viva Question Bank](05_VIVA_QUESTION_BANK.md).
