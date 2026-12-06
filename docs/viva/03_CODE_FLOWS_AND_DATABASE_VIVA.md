# 03 — Code Flows and Database Viva Preparation

## D. Important Source-Code Flows

1. **API Request → Service → Repository → Database:**
   - React component calls `apiClient` (`frontend/src/services/api/client.ts`) with `X-NEXORA-Workspace` + `X-Correlation-ID`.
   - FastAPI route validates request via Pydantic v2 schema, extracts `RequestProvenance` (`app/core/provenance.py`), and opens a request-scoped SQLAlchemy `Session` (`Depends(get_db)`).
   - Service executes business invariants inside `with db.begin():` (or `begin_nested()`), emits `AuditService.record_tier1_event` or `record_tier2_event`, and flushes/commits atomically.

2. **Sales & Stock Updates (`M05` → `M09` → `M10` → `M04`):**
   - `POST /api/v1/orders/{id}/confirm`: Locks/checks `Available Stock = Physical - Reserved`, increments `inventory.reserved_quantity`.
   - `POST /api/v1/orders/{id}/fulfill`: Creates `order_fulfillments` batch (idempotent), deducts `Physical` and `Reserved` together, appends `sale_fulfillment` in `inventory_movements`, creates `Transaction` + `TransactionItem`, and writes Tier 1 `AuditLog`.

3. **Procurement & Receiving (`M11` → `M09` → `M10`):**
   - `draft` → `submit` (Tier 2 outbox) → `approve` (Tier 1 audit; `approved` and `partially_received` POs now count toward `Incoming Stock`).
   - `POST /api/v1/purchase-orders/{id}/receive`: Creates idempotent `PurchaseOrderReceipt`, increments `inventory.current_quantity`, appends `purchase_receipt` in `inventory_movements`, updates PO status, and writes Tier 1 `AuditLog`.

4. **Forecast Generation & Persistence (`M12`):**
   - `ForecastPersistenceService.get_or_generate_sku_forecast` checks: (1) UCI ML `.joblib` via `prediction_service.get_forecast(...)` (`ml_resp.horizon_details`), (1b) operational B2B lags (`m12_b2b_service.predict_from_operational_lags`), (2) persisted `forecasts` table, or (3) operational fallback (`>= 0.0`), optionally persisting rows (`commit=True` by default, `commit=False` for Stage B3 seeds).

5. **Product Lifecycle Evaluation (`M08`):**
   - `LifecycleService._resolve_sku_age_anchor` preserves the distinction between `explicit_onboarded_date` (none on `products`), `first_observed_sales_date` (causal min sale date `<= anchor_date`), and `catalog_created_date` (`Product.created_at`).
   - `evaluate_lifecycle` computes rolling velocity, order frequency, and inactivity, applies `DDR-08` consecutive-window hysteresis (`ProductLifecycleState`), appends immutable `ProductLifecycleSnapshot` (never auto-assigning `Discontinued`), and dispatches deduplicated alerts.

6. **Audit Event & Outbox Handling (`SYS-02`):**
   - Tier 1 (`record_tier1_event`) inserts `AuditLog` synchronously in the business transaction (fail-closed).
   - Tier 2 (`record_tier2_event`) inserts `AuditOutbox` (`pending`) in the business transaction; `OutboxWorker` claims rows with `FOR UPDATE SKIP LOCKED`, inserts `AuditLog` (checking `uq_audit_idempotency` + payload match), or transitions to `retrying`/`dead_letter` via CAS.
   - `GET /api/v1/history` and `/outbox` return redacted rows to `Store Manager (Admin)` context.

7. **Alerts (`SYS-03`) & Reports (`SYS-04`):**
   - `alert_service.py` deduplicates open alerts and audits `acknowledge`/`resolve` (Tier 1).
   - `report_service.py` enforces workspace access, redacts sensitive JSON keys, neutralizes CSV formula prefixes (`=`, `+`, `-`, `@`), and audits exports (`REPORT_EXPORTED`).

8. **Returns (`M16`), Billing (`M17`), and Shipping (`M18`):**
   - `ReturnService` caps return quantities against sold/fulfilled quantities and restores `Available Stock` only for `excess_stock` (not `defective`/`damaged`).
   - `FinanceService` creates immutable INR `Invoice` rows, idempotent `Payment` rows, `CreditNote` rows, and capped `Refund` rows.
   - `ShippingService` manages `1:N` split `Shipment` rows against fulfilled/confirmed order quantities without calling external carrier APIs (`EXCL-02`).

---

## E. Database Viva Preparation

- **Primary Keys & Foreign Keys:** Every table uses `UNSIGNED_BIGINT` auto-increment `id` PKs and `ON DELETE RESTRICT` FKs so referenced history (orders, products, invoices, snapshots) cannot be orphaned.
- **Unique & Check Constraints:**
  - `uq_products_stock_code`, `uq_audit_idempotency`, `uq_outbox_idempotency`, `uq_uom_one_active`.
  - `chk_pls_no_auto_discontinued` (DB-level guard blocking `scheduled_evaluation` from setting `Discontinued`), `chk_outbox_retry`, `chk_products_price_nonneg`.
- **Transactions & Rollback:** `with session.begin():` (and `begin_nested()` savepoints) ensure multi-table updates (e.g., `inventory` + `inventory_movements` + `audit_logs`) succeed or roll back atomically.
- **Migrations (`Alembic 0001`–`0007`):** Versioned Python DDL scripts that evolve the MySQL schema deterministically (`alembic upgrade head`).
- **Why SQLite Tests Do NOT Prove MySQL Concurrency Correctness:**
  1. SQLite uses database-level file/connection locking and ignores `SELECT ... FOR UPDATE` and `SKIP LOCKED`.
  2. MySQL `GET_LOCK` / `RELEASE_LOCK` advisory locks and `CURRENT_TIMESTAMP(6)` microsecond server defaults are bypassed on SQLite.
  3. MySQL duplicate-key error codes (`1062` via PyMySQL) and `InnoDB` deadlock/lock-wait retries (`1205`, `1213`) only occur against a live MySQL 8 server.

See also: [04 — Testing & Demonstration Guide](04_TESTING_AND_DEMO_GUIDE.md) | [05 — Viva Question Bank](05_VIVA_QUESTION_BANK.md).
