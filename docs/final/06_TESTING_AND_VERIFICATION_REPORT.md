# 06 — Testing and Verification Report

This report records the **exact observed test and build results** on branch `seed` (HEAD `4921579f960ffdca75015efa408b33b0b7005ade` plus local Stage B1–B4, M08, SYS-02, Alembic logging, and M14 test additions).

## 1. Summary of Latest Executed Checks

| Check | Command | Observed Result | Scope / Qualification |
| :--- | :--- | :--- | :--- |
| **UCI Single Logging Test** | `python -m pytest backend/tests/test_stage2f_uci_sku_mapping.py::test_uci_seed_excludes_non_product_and_invalid_stock_codes_with_logging -v` | **1 passed** (`1.70s`) | Ran after `alembic/env.py` `disable_existing_loggers=False` fix |
| **UCI SKU-Mapping Group** | `python -m pytest backend/tests/test_stage2f_uci_sku_mapping.py -v` | **6 passed** (`1.91s`) | Isolated SQLite |
| **Alembic + UCI Order-Dependence Check** | `python -m pytest backend/tests/test_stage_b1_3_intelligence_and_lifecycle.py backend/tests/test_stage2f_uci_sku_mapping.py -v` | **12 passed** (`1.87s`) | Proves Alembic `env.py` no longer disables `app.services.uci_sku_seed` logger |
| **Focused SYS-02 & Stage B1–B4 Gate** | `python -m pytest backend/tests/test_sys02_audit_api.py backend/tests/test_stage_b1_6_sys02_audit_and_worker.py backend/tests/test_stage_m09_sys02_m01_integration.py backend/tests/test_stage_b1_seeds.py backend/tests/test_stage_b2_seeds.py backend/tests/test_stage_b3_seeds.py backend/tests/test_stage_b4_uci_import.py -v` | **16 passed** (`23.35s`) | Isolated SQLite + FastAPI `TestClient` |
| **M14, M18, M08, SYS-02 & Stage B1–B3 Suite** | `python -m pytest backend/tests/test_m12_m14_isolated.py backend/tests/test_m18_shipping.py backend/tests/test_stage_b1_5_shipping.py backend/tests/test_sys02_audit_api.py backend/tests/test_m08_lifecycle.py backend/tests/test_m06_m08_b1_adapters.py backend/tests/test_stage_b1_seeds.py backend/tests/test_stage_b2_seeds.py backend/tests/test_stage_b3_seeds.py -v` | **34 passed, 1 skipped** (`23.77s`) | Includes `POST /api/v1/planner/refresh` (4/4), M08 date-anchor tests (16/16), and B1–B3 seeds; 1 M18 MySQL `FOR UPDATE` test skipped (`NEXORA_TEST_MYSQL_URL` unset) |
| **Live Populated `nexora_db` API Check** | Read-only HTTP `GET` checks against running `uvicorn` (`127.0.0.1:8000`) & `PlannerService` benchmark | **19 endpoints returned `200 OK`; unfiltered M14 page 1 in `1.256s`** | Verified Stage B1–B3 seeded records across `M01`–`M18` & `SYS-02`/`SYS-03`; M14 bulk supplier lookup + lazy `UNAVAILABLE` hydration cut unfiltered `5,105`-SKU page-1 latency from `>60s` to `1.256s`; live Chrome browser inspection unavailable (`chrome.exe` / `DevToolsActivePort` absent) |
| **M14 Frontend Suite** | `npm test -- --run tests/m14-predictive-planner.test.tsx` | **1 file, 2 tests passed** (`2.62s`) | Mocked `apiClient` |
| **Full Frontend Test Suite** | `npm test -- --run` *(after dark-mode CSS & `AuditHistoryPage` fixes)* | **24 files, 86 tests passed** (`14.32s`) | Vitest + JSDOM with mocked APIs |
| **Frontend Production Build** | `npm run build` (`tsc && vite build`) | **Passed** (`4.85s`) | `1799` modules transformed cleanly |
| **Full Backend Suite (`MySQL80` running)** | `python -m pytest --tb=short -q` *(prior to `205285d` M14 merge)* | **398 passed, 2 failed, 5 skipped** (`268.11s`) | `test_setup_wizard.py` (`1045` root auth in full-suite order) and `test_startup_readiness.py` (`degraded` in full-suite order); 5 MySQL-only tests skipped |

---

## 2. Full Backend Suite Qualification & Remaining Failures
- After fixing `backend/alembic/env.py` (`disable_existing_loggers=False`), the complete backend suite (`python -m pytest --tb=short -q`) ran `405` collected tests in `292.36s` (`0:04:52`) with **396 passed, 4 failed, 5 skipped** (and `0` warnings).
- **Confirmed in full-suite execution order:** `test_stage2f_uci_sku_mapping.py::test_uci_seed_excludes_non_product_and_invalid_stock_codes_with_logging` **passed** even after earlier Alembic migration tests ran in the same process.
- **Remaining 4 failures (all caused by unavailable MySQL 8 — `MySQL80` stopped):**
  1. `test_experimental_forecast.py::test_production_readiness_probe_backward_compatibility` — failed (`status == 'degraded'` instead of `'ready'`) because `/ready` checks MySQL connectivity.
  2. `test_experimental_forecast.py::test_experimental_readiness_requires_price_service` — failed (`status == 'degraded'` instead of `'ready'`) for the same reason.
  3. `test_setup_wizard.py::test_uci_baseline_init_empty_complete_partial_and_repeated` — failed with `pymysql.err.OperationalError: (2003, "Can't connect to MySQL server on 'localhost'")`.
  4. `test_startup_readiness.py::TestStartupAndReadiness::test_10_readiness_probe_returns_200_when_ready` — failed (`status == 'degraded'` instead of `'ready'`) for the same reason.
- **5 skipped:** MySQL-specific integration tests skipped when no live MySQL 8 test database is configured. These environment-dependent tests remain **unverified** in this environment.

---

## 3. MySQL-Specific Behaviors Not Yet Verified
Because no live disposable MySQL 8 instance was running during verification (`MySQL80` stopped; `TEST_DATABASE_URL` unset), the following MySQL behaviors remain **unverified by runtime execution**:
- `SELECT ... FOR UPDATE` row locking (`M01` UoM rollover, `M18` split-shipment concurrency).
- `SELECT ... FOR UPDATE SKIP LOCKED` (`SYS-02` `OutboxWorker` concurrent worker claiming).
- `GET_LOCK` / `RELEASE_LOCK` advisory locks (`M12` retraining, Stage B4 UCI batch import).
- MySQL `DATETIME(6)` / `CURRENT_TIMESTAMP(6)` server-side timestamp precision and `ON UPDATE CURRENT_TIMESTAMP(6)`.
- MySQL duplicate-key error codes (`1062`) and constraint-name matching (`is_expected_mysql_duplicate_key_error` in idempotency & outbox delivery).

See also: [07 — Known Issues, Limitations & Future Work](07_KNOWN_ISSUES_LIMITATIONS_AND_FUTURE_WORK.md).
