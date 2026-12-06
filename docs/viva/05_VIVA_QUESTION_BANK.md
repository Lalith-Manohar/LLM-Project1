# 05 — Viva Question Bank (55 Questions & Answers)

## 1. Project Overview (Q1–Q5)
1. **Q: What problem does NEXORA solve?**
   A: It unifies retail operations (catalog, inventory, procurement, orders, sales, returns, billing, shipping) with ML demand forecasting and immutable auditing, replacing disconnected spreadsheets and standalone ML scripts.
2. **Q: Who are the four target stakeholders?**
   A: Store Manager (Admin), Inventory Staff, Purchase Manager, and Finance Staff.
3. **Q: How many core modules and supporting capabilities does NEXORA have?**
   A: 18 core modules (`M01`–`M18`) plus 4 separate supporting capabilities (`SYS-01`–`SYS-04`) — never "22 core modules".
4. **Q: Why does NEXORA separate UCI historical data from operational data?**
   A: The UCI Online Retail II dataset (2009–2011) is in `GBP` and lacks live stock/lead times, whereas live store operations run in `INR`; mixing them would corrupt revenue metrics and stock math.
5. **Q: What are NEXORA's explicit exclusions (`EXCL-01`–`EXCL-08`)?**
   A: No E-Way bills, external carrier APIs, automatic PO dispatch emails, autonomous price markdowns, AI chatbots, market-basket mining, LP solvers, or UCI customer-address scraping.

## 2. Architecture (Q6–Q11)
6. **Q: Describe NEXORA's four architectural tiers.**
   A: React 18 TypeScript SPA (`frontend/`), FastAPI REST/orchestration layer (`/api/v1`), Scikit-learn/Joblib ML engine (`backend/ml/`), and MySQL 8 InnoDB persistence (`SQLAlchemy 2.x` + `Alembic`).
7. **Q: Why is the frontend restricted to two primary pages (`/` and `/dashboard`)?**
   A: `/` handles workspace selection and `/dashboard` hosts all module tabs with an in-header switcher, avoiding fragmented per-role apps.
8. **Q: How does the backend know which workspace triggered an action?**
   A: The frontend sends `X-NEXORA-Workspace` and `X-Correlation-ID` headers, parsed by `get_request_provenance` (`app/core/provenance.py`).
9. **Q: Why are `.joblib` models loaded during FastAPI `lifespan` startup instead of per request?**
   A: Loading once into RAM makes inference fast and read-only, and prevents expensive disk I/O or retraining inside HTTP requests.
10. **Q: Why does NEXORA have a separate CLI `outbox_worker`?**
    A: It drains Tier 2 `audit_outbox` rows asynchronously without blocking user-facing API transactions, while keeping `ENABLE_DEV_OUTBOX_WORKER = False` by default.
11. **Q: What is the difference between production forecast routes and `/api/v1/experimental/*`?**
    A: Experimental Task 12 routes and `PITPriceService` are isolated from production baseline models and `/ready` contracts.

## 3. Frontend (Q12–Q16)
12. **Q: How does `WorkspaceContext` work?**
    A: It stores the active workspace (`nexora.workspace`), filters visible dashboard tabs, and attaches `X-NEXORA-Workspace` to API requests.
13. **Q: How does `apiClient` communicate with FastAPI?**
    A: Using typed `fetch` wrappers (`frontend/src/services/api/client.ts`) returning parsed JSON or raising structured `ApiError(status, message, detail)`.
14. **Q: How does `AuditHistoryPage.tsx` avoid misleading users about audit coverage?**
    A: It displays the backend's `coverage_notice` stating that only instrumented Tier 1 and delivered Tier 2 events are recorded.
15. **Q: How does `SYS-04` prevent CSV formula injection?**
    A: Both backend export and frontend helpers prefix cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r`.
16. **Q: How was the frontend verified?**
    A: All `24` Vitest test files (`86` tests) and `npm run build` (`tsc && vite build`) passed.

## 4. Backend & APIs (Q17–Q22)
17. **Q: How many OpenAPI paths does FastAPI expose?**
    A: `124` OpenAPI paths under `/api/v1` plus `/`, `/health`, `/ready`, `/docs`, and `/redoc`.
18. **Q: What is the difference between `/health` and `/ready`?**
    A: `/health` checks FastAPI liveness (`200`), while `/ready` checks ML models, historical CSV, and MySQL DB connectivity (`degraded` if MySQL is down).
19. **Q: Why do `DELETE` routes on `/api/v1/invoices/{id}`, `/credit-notes/{id}`, and `/refunds/{id}` reject requests?**
    A: Financial records are immutable (`DDR-04`); corrections must use credit notes or compensating reversals.
20. **Q: How do M05/M11/M17 endpoints prevent duplicate writes on network retries?**
    A: Through `idempotency_key` checks (`idempotency_records` / unique constraints) returning the original result on identical replay or `409 Conflict` on payload mismatch.
21. **Q: Why did `test_stage_b3_seeds.py` fail only when run after `app.main` was imported?**
    A: `app.main` initialized `prediction_service`, activating the ML branch in `forecast_persistence_service.py`, which referenced `ml_resp.forecast_details` instead of `ForecastResponse.horizon_details`.
22. **Q: Why does `test_stage_b3_seeds.py` use `commit=False` when calling `forecast_persistence_service`?**
    A: So the seed script owns the outer transaction and can roll back cleanly during `--dry-run`.

## 5. Database (Q23–Q28)
23. **Q: Why does NEXORA use `DECIMAL` (`Numeric`) instead of `FLOAT` for money and quantities?**
    A: Binary floating-point causes rounding drift; `DECIMAL(10,2)` / `DECIMAL(14,4)` preserves exact financial and UoM math.
24. **Q: What are the 7 Alembic migrations (`0001`–`0007`)?**
    A: `0001` foundation/audit, `0002` config/parties, `0003` orders/movements, `0004` sales/POs, `0005` intelligence/alerts, `0006` finance/returns, `0007` shipping.
25. **Q: How does `uom_conversions` guarantee only one active conversion per `(product_id, uom_code)`?**
    A: Half-open `[effective_from, effective_to)` rollover inside a locked transaction plus MySQL generated-column unique constraint `uq_uom_one_active`.
26. **Q: Why do foreign keys use `ON DELETE RESTRICT`?**
    A: To prevent accidental deletion of products, suppliers, customers, or orders that have historical transactions or audit trails.
27. **Q: Why don't SQLite tests prove MySQL concurrency correctness?**
    A: SQLite ignores `FOR UPDATE` and `SKIP LOCKED`, lacks MySQL `GET_LOCK` and `DATETIME(6)` defaults, and does not raise PyMySQL `1062`/`1205`/`1213` errors.
28. **Q: Why did `alembic/env.py` break `caplog` in `test_stage2f_uci_sku_mapping.py`?**
    A: `fileConfig(config.config_file_name)` defaulted to `disable_existing_loggers=True`, disabling `app.services.uci_sku_seed` when Alembic tests ran earlier in the same process.

## 6. ML & Forecasting (Q29–Q34)
29. **Q: What are the 4 UCI transaction streams in `preprocessing.py`?**
    A: `gross_sales` (positive qty/price, no `'C'` prefix — sole ML training stream), `cancellation` (`'C'` prefix), `return_credit` (`Quantity < 0`), and `exceptional` (`Price <= 0`).
30. **Q: How does NEXORA prevent data leakage in ML features?**
    A: Calendar features, shifted lags (`Lag1/7/14/28`), and rolling means (`RollingMean7/28`) use only strictly past values (`<= t-1`), evaluated with chronological splits using MAE, RMSE, and WAPE.
31. **Q: What four horizons does M12 support?**
    A: `7`, `15`, `30`, and `90` days, with outputs clamped to `max(0, y_hat)`.
32. **Q: What happens when an operational SKU is not in the UCI CSV?**
    A: `M12` checks `DailyDemandObservation` operational lags (`>= 29` days), then persisted forecasts, then safe operational fallback (`>= 0.0`).
33. **Q: What is `demand_quarantine` (`DDR-06`)?**
    A: A holding table for malformed B2B demand inputs (e.g., missing UoM conversion) so bad rows are isolated without crashing the aggregation pipeline.
34. **Q: What is `pit_sku_price_history.json`?**
    A: A verified immutable Point-in-Time price lookup used by Task 12 experimental models (SHA-256 verified unchanged).

## 7. Individual Business Modules (Q35–Q44)
35. **Q: What are the 5 inventory metrics (`DDR-03`)?**
    A: `Physical` (`current_quantity`), `Reserved` (`reserved_quantity`), `Available` (`Physical - Reserved`), `Incoming` (unreceived qty on `approved`/`partially_received` POs), and `Projected` (`Available + Incoming`).
36. **Q: Why don't `draft` or `submitted` POs count toward `Incoming Stock`?**
    A: Only human-approved POs (`approved`, `partially_received`) represent committed incoming supply (`DDR-02`, `DDR-09`).
37. **Q: How does `M14` calculate Replenishment Risk Threshold (`DDR-01`)?**
    A: `Lead-Time Demand = (Forecast Demand / Horizon Days) × Supplier Lead Time Days`, and `Threshold = Lead-Time Demand × Safety Factor (1.20)`.
38. **Q: What happens in `M14` if a SKU has no supplier lead time?**
    A: Lead time is resolved `supplier_products` → `suppliers` → `UNAVAILABLE` (never fabricated).
39. **Q: How does `M08` prevent flickering between lifecycle stages (`DDR-08`)?**
    A: `ProductLifecycleState` requires consecutive matching evaluation windows (`lifecycle_hysteresis_windows`) before committing a transition.
40. **Q: Can `M08` automatically mark a product `Discontinued`?**
    A: No — both service logic and DB check constraint `chk_pls_no_auto_discontinued` block auto-discontinuation; only an explicit Store Manager action can set `Discontinued`.
41. **Q: Why was `SqlAlchemyLifecycleRepository` fixed to use `first_observed_sales_date` instead of `Product.created_at` for UCI SKUs?**
    A: Seeded UCI products have `Product.created_at` in 2026 while UCI anchor is `2011-12-09`, which clamped `sku_age_days` to `0` and trapped 2009–2011 SKUs in `Introduction`.
42. **Q: Does `M08` treat `first_observed_sales_date` as the product's onboarding date?**
    A: No — `onboarded_date` remains `None` when absent on `products`, and `sku_age_anchor_source` explicitly reports `first_observed_sales_date`, `catalog_created_date`, `explicit_onboarded_date`, or `cold_start_no_history`.
43. **Q: How does `M16` handle `excess_stock` vs `defective` returns?**
    A: Only `excess_stock` restores warehouse `Available Stock`; `defective`/`damaged` items are tracked separately without polluting sellable stock.
44. **Q: How does `M18` handle shipping without FedEx/DHL APIs (`EXCL-02`)?**
    A: It manages internal warehouse pick lists, `1:N` split shipments, printable packing slips, and dispatch labels.

## 8. Security & Audit (Q45–Q49)
45. **Q: Explain Tier 1 vs Tier 2 auditing (`DDR-10`).**
    A: Tier 1 (`record_tier1_event`) writes `audit_logs` synchronously in the business transaction and rolls back on failure; Tier 2 (`record_tier2_event`) writes `audit_outbox` in-transaction for async `OutboxWorker` delivery.
46. **Q: How does `OutboxWorker` handle duplicate delivery attempts?**
    A: It catches `uq_audit_idempotency`, compares the payload field-by-field against `AuditLog`, ignores exact replays, and raises `OutboxPayloadMismatchError` on conflict.
47. **Q: Is `X-NEXORA-Workspace` a security boundary?**
    A: No — it is client-supplied UI context only; direct HTTP callers can set `X-NEXORA-Workspace: store_manager`.
48. **Q: How does `GET /api/v1/history` protect sensitive values?**
    A: `redact_sensitive_audit_data` masks keys containing `password`, `token`, `secret`, `api_key`, `authorization`, `cookie`, `credential`, `private_key`, `ssn`, or `pan` as `"[REDACTED]"`.
49. **Q: Why is manual dead-letter replay disabled?**
    A: `OutboxWorker.replay_dead_letter` raises `OutboxReplayDisabledError` until server-side authentication and RBAC exist.

## 9. Testing & Deployment (Q50–Q52)
50. **Q: What did the latest verification runs establish?**
    A: Frontend `24/24` files (`86/86` tests) + `npm run build` passed; focused backend gate (`16/16`), UCI group (`6/6`), and Alembic+UCI (`12/12`) passed on SQLite.
51. **Q: Why were 4 tests failing in the earlier full backend run (`395 passed, 5 failed, 5 skipped`)?**
    A: `MySQL80` was stopped (affecting `/ready` and `test_setup_wizard.py`), plus the `alembic/env.py` logging bug (subsequently fixed and verified).
52. **Q: What must happen before deploying to production?**
    A: Provision MySQL 8, run `alembic upgrade head`, run MySQL concurrency/integration tests, and add server-side authentication + RBAC.

## 10. Limitations & Future Work (Q53–Q55)
53. **Q: Which modules still have partial audit instrumentation?**
    A: `SupplierService` CRUD (`M02`), `forecast_persistence_service` fallback (`M12`), and M08 `HybridLifecycleRepository` / scheduled snapshots.
54. **Q: Why is `M08`'s HTTP route singleton still using `HybridLifecycleRepository`?**
    A: Because the route layer was kept backward-compatible with in-memory/CSV mode while `SqlAlchemyLifecycleRepository` was built for Stage B1/B3 DB persistence.
55. **Q: What schema change would be needed if true product launch dates must be stored?**
    A: Adding a nullable `onboarded_date` column to `products` via a new Alembic migration, rather than inferring it from `created_at` or first sale.
