# NEXORA Developer Integration Guide

> **Current integration baseline — 5 December 2026:** M02 Supplier Management and M03 Customer Management are already integrated on `main`; do not recreate their routes, schemas, services, or page components. PR #12 also established the five-group/eleven-tab navigation and reusable contextual navigation. Branch from the latest `origin/main`, inspect existing code first, and update documentation when implementation status changes. Current release details: [Current Implementation & Release Status](IMPLEMENTATION_STATUS_2026-12-05.md).


This guide explains how module developers (including **M03 Customer Management** and future modules) set up NEXORA locally, connect to the shared **`nexora_db`** MySQL 8 database, reuse centralized services, and submit clean integrations without breaking existing modules.

---

## A. Getting the Project Running

1. **Prerequisites:** Install Python `3.10+` (`PATH` enabled), Node.js LTS (`v18+`), and MySQL Server `8.0.16+` (`MySQL80` service running).
2. **Open Terminal:** Navigate to `D:\Nexora\NEXORA-FINAL`.
3. **Launch:** Run:
   ```powershell
   .\start.ps1
   ```
4. **Enter SQL Password:** Enter your MySQL `root` password in the hidden prompt (`Read-Host -AsSecureString`). The password is kept only in process memory and is never saved to `.env` or disk.
5. **Automatic DB Setup:** `start.ps1` connects to **`nexora_db`** (creating it with `utf8mb4` / `utf8mb4_unicode_ci` only if absent, never resetting existing data) and runs `alembic upgrade head`.
6. **Verify Readiness:** Open:
   - Frontend: `http://localhost:5173`
   - Backend Swagger: `http://localhost:8000/docs`
   - Readiness Probe: `http://localhost:8000/ready?require_db=true` (returns `200`, `status: "ready"`)

---

## B. Shared Database Architecture

NEXORA uses **one shared MySQL 8 database (`nexora_db`)**, **one SQLAlchemy 2.x engine/session factory**, and **one linear Alembic migration chain** (`0001_stage1_foundation` $\rightarrow$ `0007_shipping`).

- **Configuration & Session Management:**
  - `backend/app/core/config.py`: `Settings` reads `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` (default `nexora_db`) from environment variables or optional local `.env`.
  - `backend/app/db/session.py`: `get_engine()`, `get_session_factory()`, `get_db()` (FastAPI dependency), `session_scope()`.
- **Existing Schema (`44` tables across `0001`–`0007_shipping`):**
  - `backend/app/models/`:
    - `product.py` (`categories`, `products`, `uom_conversions`)
    - `inventory.py` (`inventory`)
    - `inventory_movement.py` (`inventory_movements`)
    - `supplier.py`, `supplier_product.py` (`suppliers`, `supplier_products`)
    - `customer.py` (`customers`)
    - `order.py` (`orders`, `order_items`, `order_fulfillments`, `order_fulfillment_items`)
    - `transaction.py` (`transactions`, `transaction_items`)
    - `purchase_order.py`, `finance.py`, `returns.py`, `shipping.py`, `lifecycle.py`, `forecasting.py`, `demand.py`, `monitoring.py`
    - `audit.py` (`audit_logs`, `audit_outbox`), `idempotency_record.py` (`idempotency_records`), `operational_setting.py` (`operational_settings`)
- **Centralized Shared Services (Reuse — Never Duplicate):**
  - **Audit (`SYS-02`):** `backend/app/services/audit_service.py` — `audit_service.record_tier1_event(...)` (fail-closed in-transaction for critical/reversal actions) and `audit_service.record_tier2_event(...)` (outbox-backed for standard CRUD).
  - **Idempotency:** `backend/app/services/idempotency.py` — `idempotency_service.lookup_for_replay(...)` / `record_completed(...)`.
  - **Inventory Onboarding:** `backend/app/services/inventory_foundation.py` — `M09InventoryInitializer`, `M09FractionalPolicyChecker`.
  - **Lifecycle:** `backend/app/services/lifecycle_state_service.py`.

---

## C. M03 Customer Management — Specific Integration Instructions

### What Already Exists in `NEXORA-FINAL`
- **ORM Model:** `backend/app/models/customer.py` (`Customer` mapped to `customers`, created in `0002_shared_config_and_parties.py`). Already referenced by `orders.customer_id` (`M05`) and `transactions.customer_id` (`M04`).
- **Schemas:** `backend/app/schemas/customer.py` (`CustomerCreate`, `CustomerUpdate`, `CustomerStatusUpdate`, `CustomerResponse`, `PaginatedCustomerResponse`).
- **Service:** `backend/app/services/customer_service.py` (`list_customers`, `get_customer`, `create_customer`, `update_customer`, `set_customer_status` with `CUSTOMER_CREATED`, `CUSTOMER_UPDATED`, `CUSTOMER_STATUS_UPDATED` Tier 2 audit events).
- **API Routes:** `backend/app/api/routes/customers.py` (`/api/v1/customers` CRUD, search, `is_active` filter, status toggle; registered in `backend/app/api/routes/__init__.py`).
- **Frontend:** `frontend/src/features/M03-CustomerManagement/` (`M03Page.tsx`, `services/m03Api.ts`, `types/index.ts`), registered in `moduleRoutes.tsx` and enabled in `src/utils/modules.ts` (`implemented: true`).
- **Tests:** Cross-module coverage in `backend/tests/test_m03_and_workflows.py` and UI test in `frontend/tests/setup-wizard-and-m03.test.tsx`.

### What Remains / How the M03 Developer Should Extend It
- **Still Optional / Not Yet Built:** Separate dedicated M03 backend unit test file (`test_m03_customers.py`), customer order/sales history view, `shipping_address` / `state` / `uci_customer_ref` editing fields in `M03Page.tsx`.
- **Important Constraints:**
  - `EXCL-08`: Never scrape customer addresses from UCI records; customers are manually maintained.
  - Workspace selection (`X-NEXORA-Workspace`) is UI operational context only (no login/JWT/RBAC).
  - Active/inactive customer checks in `M04` (`sales_service.py`) and `M05` (`order_service.py`) already enforce `cust.is_active` on `POST /api/v1/sales` and `POST /api/v1/orders/{id}/confirm`.

### 10-Step Integration Procedure for M03 & Other Developers
1. **Start from the final shared baseline** (`origin/feat/m02-supplier-management` once merged to `main`, or branch directly from the latest integrated baseline — `origin/Sai-Suhas-03-Module` at `8c81309` currently contains only `documentation_audit/` markdown files).
2. **Create or rebase onto a clean feature branch** (e.g., `git checkout -b feat/m03-customer-enhancements` from the latest integrated baseline) — do **not** re-add duplicate `customers.py`, `customer_service.py`, `schemas/customer.py`, or `M03Page.tsx` files that are already integrated.
3. **Inspect existing shared models and services** (`models/customer.py`, `services/customer_service.py`, `services/audit_service.py`) before writing new code.
4. **Reuse existing tables and common services** (`customers`, `audit_service`, `normalize_workspace_header`).
5. **Avoid duplicate models, migrations, routes, or validation logic.**
6. **Add Alembic migrations only when genuinely required** (new columns/tables not in `0001`–`0007_shipping`).
7. **Ensure migrations chain cleanly from the current Alembic head (`0007_shipping`)** with working `upgrade()` and `downgrade()`.
8. **Run focused backend and frontend tests** (`pytest`, `npm run typecheck`, `npm test`, `npm run build`).
9. **Test customer workflows end-to-end against persistent `nexora_db`** (create customer $\rightarrow$ create sale/order $\rightarrow$ deactivate customer $\rightarrow$ verify blocked with `409`).
10. **Submit changes as a clean, reviewable branch or pull request** without committing `.env`, `.venv`, `node_modules`, or passwords.

---

## D. Rules for Future Modules (Modular Integration Contract)

- Each module owns its business logic (`app/services/`, `app/api/routes/`, `frontend/src/features/<Module>/`).
- Shared infrastructure (`config.py`, `session.py`, `audit_service.py`, `idempotency.py`, `apiClient`) remains centralized.
- **Never** create a separate database or SQLite fallback in production code.
- **Never** call `Base.metadata.create_all()` in runtime app code; use Alembic migrations only.
- **Never** modify another module's tables or invariants without coordination.
- **Never** hardcode passwords or commit `.env` files.
- **Never** write destructive migrations (`DROP TABLE`, `TRUNCATE`) without explicit approval.
- Every integration must preserve existing module tests and `pit_sku_price_history.json`.

### Pre-PR Module Checklist
- [ ] Reuses shared `get_db`, `Base`, `audit_service`, and `normalize_workspace_header`
- [ ] Zero duplicate models or competing DB configurations
- [ ] Single Alembic head verified (`alembic heads`)
- [ ] Backend `pytest` passes
- [ ] Frontend `npm run typecheck`, `npm test`, and `npm run build` pass
- [ ] No secrets or `.env` committed
