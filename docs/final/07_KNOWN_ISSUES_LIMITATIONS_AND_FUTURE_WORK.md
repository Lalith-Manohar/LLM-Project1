# 07 — Known Issues, Limitations, and Future Work

This document separates **confirmed current limitations** observed in the repository from **proposed future improvements**.

---

## 1. Confirmed Current Limitations

### Security & Access Control
1. **No Server-Side User Authentication or Identity-Backed RBAC:**
   - `X-NEXORA-Workspace` (`store_manager`, `inventory_staff`, `purchase_manager`, `finance_staff`) is **client-supplied workspace context only**, not verified against any server-side user account, session, or JWT token.
   - Any direct HTTP caller can pass `X-NEXORA-Workspace: store_manager` to reach governance-scoped routes (`/api/v1/history`, `/api/v1/history/outbox`, `/api/v1/reports`, `/api/v1/settings/*`, `/api/v1/intelligence/lifecycle/{id}/discontinue`).
2. **Manual Outbox Dead-Letter Replay Disabled:**
   - `OutboxWorker.replay_dead_letter` raises `OutboxReplayDisabledError` intentionally until server-side authentication and authorization are implemented.

### Database & Runtime Verification
3. **Live MySQL 8 Runtime Unverified:**
   - `MySQL80` was stopped during verification; all executed persistence tests ran against isolated SQLite databases.
   - MySQL-only `FOR UPDATE`, `SKIP LOCKED`, `GET_LOCK`, `DATETIME(6)`, and MySQL duplicate-key error paths remain unverified against a live MySQL 8 server.
   - Four readiness/setup tests fail when MySQL 8 is not running (`test_experimental_forecast.py` x2, `test_startup_readiness.py`, `test_setup_wizard.py`).
4. **Full UCI Historical Import & Real DB Seeding Not Executed:**
   - Stage B4 (`uci_historical_sales_seed.py`) and Stage B1–B3 seeds were verified only in isolated SQLite test databases, not against a live development/production MySQL database.

### Module & Instrumentation Gaps
5. **M08 Dual Repository Path, `4,905` vs `5,105` Total & Missing `onboarded_date` Column:**
   - `SqlAlchemyLifecycleRepository` (used by `lifecycle_seed.py` and SQLite tests) persists to MySQL/SQLite and distinguishes `catalog_created_date` (`Product.created_at`) from `first_observed_sales_date` without inventing `onboarded_date`.
   - However, the default HTTP route singleton (`lifecycle_service` in `lifecycle_service.py`) still uses `HybridLifecycleRepository` loading `daily_product_demand.csv` (`4,905` SKUs), whereas `M14` `/api/v1/planner/recommendations` queries MySQL `products` (`5,105` SKUs), explaining the expected `4,905` vs `5,105` count difference.
6. **M14 Unfiltered Portfolio Performance (Mitigated):**
   - `PlannerService.get_recommendations` now resolves supplier lead times in bulk and skips `.joblib` inference for off-page `UNAVAILABLE` SKUs (reducing `5,105`-SKU page-1 latency on `nexora_db` from `>60s` to `1.256s` while preserving global ranking); however, `POST /api/v1/planner/refresh` and portfolios with thousands of *supplier-mapped* SKUs still evaluate each mapped SKU synchronously.
7. **Partial SYS-02 Instrumentation Coverage:**
   - `SupplierService` CRUD (`M02`), `forecast_persistence_service.py` fallback (`M12`), and M08 scheduled snapshot evaluations do not emit `audit_logs` rows. `AuditHistoryPage.tsx` explicitly surfaces `coverage_notice` to avoid implying complete coverage.
8. **SYS-03 In-Memory Alert Singleton in Some Paths:**
   - `InMemoryAlertPublisher` is used for M08/Stage B3 in-memory alert publishing alongside the `alerts` DB table used by `alert_service.py`.

---

## 2. Proposed Future Work
1. **Live MySQL 8 Verification Suite Execution:** Provision a disposable MySQL 8 instance, apply `alembic upgrade head`, and run `test_stage1_mysql_integration.py`, `test_stage2e_mysql_m01_integration.py`, `test_m18_shipping.py`, `test_setup_wizard.py`, and readiness probes.
2. **Server-Side Authentication & RBAC:** Introduce authenticated user principals and server-enforced roles before exposing `/api/v1/history*`, governance settings, or enabling manual `audit_outbox` dead-letter replay in production.
3. **Wire `SqlAlchemyLifecycleRepository` to M08 HTTP Routes:** Transition `lifecycle.py` routes from `HybridLifecycleRepository` to request-scoped SQLAlchemy sessions once MySQL runtime is active.
4. **Optional `products.onboarded_date` Migration:** Add a nullable `onboarded_date` column via a future Alembic migration if operational SKUs require an explicit launch date separate from `created_at`.
5. **Close Remaining Audit Instrumentation Gaps:** Instrument `SupplierService` CRUD and `forecast_persistence_service` operational persistence with SYS-02 Tier 2/Tier 1 events.
6. **Frontend Bundle Code-Splitting:** Split large Vite chunks (`dist/assets/index-*.js` at `640.46 kB`) via dynamic `import()` if deployment bandwidth optimization is desired.

See also: [06 — Testing & Verification Report](06_TESTING_AND_VERIFICATION_REPORT.md).
