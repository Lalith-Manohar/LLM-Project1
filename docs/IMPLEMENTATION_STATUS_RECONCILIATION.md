# NEXORA — Implementation Status Reconciliation

- **Baseline:** main at eca18aff4c436fa81868a45d9786e1a97196da0c
- **Reviewed:** 7 December 2026
- **Purpose:** Current high-level implementation snapshot reconciled against the root README, router registry, frontend package, migrations and dedicated acceptance evidence.

> Implemented does not mean every feature has complete production acceptance. Preserve module-specific verification qualifications.

## 1. Application foundation

| Area | Repository evidence | Status / qualification |
|---|---|---|
| Backend | FastAPI application, route composition, Pydantic schemas, SQLAlchemy services and Alembic | Implemented |
| Database | MySQL 8 / InnoDB target; migrations 0001 through 0008_demo_users; root README reports 45 tables | Implemented; deployed state depends on migrations |
| Frontend | React 18, TypeScript 5, Vite, React Router, Tailwind, Lucide, Vitest and Testing Library | Implemented |
| Workspace/demo-user context | demo_users migration and provenance headers | Implemented as demo context, not full authentication |
| ML production path | UCI historical data, four horizon artifacts and FastAPI inference | Implemented |
| Experimental ML | Separate Task 12 / comparative paths | Experimental; isolated from production readiness |
| Bootstrap | app.seeds.demo_init with optional intelligence seeds | Implemented; see root README |

## 2. Core modules

The root README at this baseline identifies M01–M18 as implemented. The following preserves that high-level status while recording important qualifications.

| ID | Module | Current snapshot | Qualification |
|---|---|---|---|
| M01 | Product Management | Product/category catalog, UoM conversion and historical unpriced display | Implemented; verify transactional UoM edge cases against named tests |
| M02 | Supplier Management | Supplier profiles and supplier-product terms | Implemented; audit coverage is not complete for every CRUD path |
| M03 | Customer Management | Customer intake and protected walk-in guest baseline | Implemented baseline |
| M04 | Sales Management | Operational sales and historical UCI separation; reversal workflows | Implemented |
| M05 | Order Management | Order lifecycle, reservations, fulfillment and cancellation | Implemented |
| M06 | Business Intelligence | KPIs, trends, rankings and separated historical/operational streams | Implemented |
| M07 | Seasonal Demand | Seasonal demand views and API | Implemented |
| M08 | Product Lifecycle | Lifecycle stages, settings and stock-code/ID lookup | Implemented; route has a documented hybrid-vs-SQLAlchemy repository distinction |
| M09 | Inventory Control | Physical, reserved, available, incoming and projected stock metrics | Implemented |
| M10 | Stock Movement | Inventory movement history | Implemented |
| M11 | Purchase Planning | Simulation, POs, approvals and receipts | Implemented |
| M12 | Demand Forecasting | 7/15/30/90-day inference and MySQL forecast-related paths | Implemented; advisory-lock and some persistence/audit fallback paths remain qualified |
| M13 | Price & Revenue Intelligence | Observational price/revenue analytics | Implemented; no autonomous price changes |
| M14 | Predictive Planner | Recommendations, SKU evaluation, refresh and PO handoff | Implemented; MySQL advisory-lock concurrency needs its own evidence |
| M15 | Anomaly Detection | Anomaly scan, settings and event paths | Implemented; empty event tables do not prove missing code |
| M16 | Return Intelligence | Return intake, disposition and analytics | Implemented |
| M17 | Billing & Finance | Invoices, payments, credit notes, refunds and reconciliation | Implemented |
| M18 | Shipping & Delivery | Internal shipping workflow, split shipments and shipment events | Implemented; MySQL concurrency acceptance passed (Section 4) |

## 3. Supporting capabilities

| ID | Capability | Current snapshot | Qualification |
|---|---|---|---|
| SYS-01 | Workspace Selection | Selector, switcher and demo-user context | Implemented; not authentication/RBAC |
| SYS-02 | Centralized History & Audit | Audit history/outbox APIs and worker | Implemented; coverage is not universal; SKIP LOCKED and dead-letter replay have limitations |
| SYS-03 | Smart Alerts | Alert routes, UI and acknowledge/resolve | Implemented; some publisher paths are in-memory |
| SYS-04 | Reports & Export | Report previews and CSV/JSON exports | Implemented; verify formula-safe export and audit behavior through named tests |

## 4. M18 MySQL acceptance evidence

The dedicated [M18 acceptance report](M18_MYSQL_ACCEPTANCE_TEST.md) records MySQL 8.0.46 / InnoDB on isolated nexora_test_db, migration chain through 0008_demo_users, six SQLite/OpenAPI tests plus the MySQL concurrent split-shipment test, and **7 passed, 0 failed, 0 skipped**. Persisted-row assertions passed; the competing requests did not oversell.

This supersedes older statements that M18's MySQL FOR UPDATE test was skipped or unverified. It does not prove every other MySQL locking path in NEXORA.

## 5. Frontend and backend verification qualifications

Earlier recorded project verification reported frontend Vitest at 26/26 files and 96/96 tests, TypeScript no-emit checking passing, and production build passing. These are historical recorded results, not a fresh rerun at this documentation commit.

Do not claim the entire backend suite passed as one clean invocation. Focused suites and M18's dedicated MySQL acceptance result are separate evidence. Environment-dependent full-suite failures and other unverified MySQL paths remain documented.

## 6. Interpretation rules

1. Implemented is not the same as fully verified. Preserve qualifications for M02, M08, M12, M14 and SYS-02.
2. Empty optional intelligence tables may be waiting for their seed or triggering workflow.
3. Historical UCI analytics are GBP; current operational showcase transactions are INR.
4. Optional intelligence seeds are separate from standard operational demo initialization.
5. The presence of the historical CSV does not mean a full UCI import has been performed.
6. Workspace UI visibility is not a security boundary.

## 7. Sources reviewed

Root README, backend route registry, migrations 0001–0008, frontend package and README, M18 acceptance report, existing module guide, testing report and known-issues report. For exact contracts and constraints, inspect source code and migrations at the baseline commit.
