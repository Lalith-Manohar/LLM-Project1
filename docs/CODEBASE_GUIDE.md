# CODEBASE_GUIDE.md — NEXORA Developer Navigation & Architecture Guide

This guide helps developers and evaluators quickly locate modules, trace data flows, and understand the architectural invariants in **NEXORA** (`React 18 + TypeScript + FastAPI + MySQL 8 + Scikit-learn`).

---

## 1. Repository Overview

```text
.
├── backend/
│   ├── alembic/                  # Schema migrations (0001_stage1_foundation -> 0008_demo_users)
│   ├── app/
│   │   ├── api/routes/           # Domain FastAPI routers mounted via app/api/routes/__init__.py
│   │   ├── core/                 # Settings, destructive-test guard (config.py), provenance.py
│   │   ├── db/                   # SQLAlchemy 2.x engine & session factory (session.py)
│   │   ├── models/               # 45-table InnoDB ORM models (catalog, orders, shipping, finance, audit)
│   │   ├── schemas/              # Pydantic v2 request/response contracts
│   │   ├── seeds/                # Idempotent demo_init.py with protected nexora_db guard
│   │   └── services/             # Business logic, Tier 1/Tier 2 audit, ML inference wrappers
│   ├── ml/
│   │   ├── data/                 # Raw UCI Online Retail II CSV & processed PIT JSON cache
│   │   ├── models/               # Pre-trained 7/15/30/90d .joblib demand models
│   │   └── src/                  # Preprocessing, leakage-free features, PIT price service
│   └── tests/                    # Pytest suites (SQLite fixtures & guarded MySQL tests)
├── frontend/
│   ├── index.html                # Inter & JetBrains Mono fonts + SPA mount
│   ├── tailwind.config.js        # Semantic HSL tokens, font families, Linear shadow scale
│   ├── vite.config.ts            # Vite 6 dev server, API proxy, Vitest jsdom config
│   ├── src/
│   │   ├── main.tsx              # ReactDOM root mount
│   │   ├── app/                  # AppProviders, AppRouter, moduleRoutes, DashboardLayout
│   │   ├── components/navigation/# Linear-inspired Sidebar & WorkspaceSwitcher
│   │   ├── components/shared/    # Reusable UI primitives (Button, Card, Table, Modal, Input, etc.)
│   │   ├── contexts/             # ThemeContext (light/dark) & WorkspaceContext
│   │   ├── features/             # M01–M18 feature modules & SetupWizard
│   │   ├── pages/                # WorkspaceSelectionPage (/), DashboardPage, ConsolidatedTabPage
│   │   ├── services/             # Typed fetch client (api/client.ts) & domain API modules
│   │   ├── styles/globals.css    # --nx-* surface tokens, HSL channel vars, motion keyframes
│   │   ├── system/               # UserManagementPage, AuditHistoryPage, NotificationsPage, ReportsExportsPage
│   │   ├── utils/                # modules.ts (18-module + 4-SYS registry), contextualNavigation.ts
│   │   └── workspaces/           # WorkspaceDashboard overview & Live Operational Pulse
│   └── tests/                    # Vitest + React Testing Library suites (26 files, 96 tests)
├── docs/                         # Technical Blueprint, Schema, API Docs, Roadmap, Known Issues
├── start.ps1                     # Windows launcher (MySQL80 + Alembic + FastAPI + Vite)
└── README.md
```

---

## 2. Architecture Breakdown

### Frontend Architecture
- **Entrypoint & Providers:** `frontend/src/main.tsx` mounts `AppProviders` (`ThemeProvider` → `WorkspaceProvider` → `BrowserRouter`) and `AppRouter`.
- **Two-Page Routing (`AppRouter.tsx`):** Strictly `/` (`WorkspaceSelectionPage`), `/dashboard` + `/dashboard/tab/:tabId` + `/dashboard/:moduleId` (`DashboardPage`), and `/setup` (`SetupWizardPage`).
- **Workspace & Provenance (`WorkspaceContext.tsx`, `services/api/client.ts`):** Persists `nexora.workspace` and `nexora.demo_user` in `localStorage` and attaches `X-NEXORA-Demo-User` and `X-NEXORA-Workspace` headers to API requests.
- **Navigation & Context (`utils/modules.ts`, `utils/contextualNavigation.ts`, `Sidebar.tsx`, `ConsolidatedTabPage.tsx`):** Maps the 18 core modules into 11 consolidated tabs across 5 business groups, filters visibility per workspace, and propagates `entityType`, `entityId`, `sku`, and `returnTo` across related modules via `EntityContextBanner` and `RelatedModulesMenu`.
- **Shared UI Primitives (`src/components/shared/`):** `Button`, `Card`, `Input`, `Select`, `Table`, `StatusBadge`, `Modal` (focus trap + `Escape` + focus restoration), `PageHeader`, `EmptyState`, `ErrorState`, `Skeleton`, `LoadingSpinner`, `BackendStatusBadge`.

### Backend Architecture
- **FastAPI Entry (`backend/app/main.py`):** Lifespan initializes production ML models, historical UCI CSV index, experimental Task 12 models, PIT price cache (`ensure_loaded()`), and the SYS-02 Tier 2 `audit_outbox` background worker.
- **Route Registration (`backend/app/api/routes/__init__.py`):** Mounts all domain routers under `/api/v1`.
- **Provenance & Guardrails (`app/core/provenance.py`, `app/core/config.py`):** Validates `X-NEXORA-Demo-User` against `demo_users` and checks workspace assignment (`403` on mismatch/inactive). `require_destructive_mysql_test_url()` enforces `NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS=1` and non-`nexora_db` targets.
- **Audit & Outbox (`app/services/audit_service.py`):** Tier 1 mutations write `audit_logs` inside the business transaction (fail-closed); Tier 2 non-blocking audit events enqueue to `audit_outbox` for background delivery.
- **Seeds & Migrations (`app/seeds/demo_init.py`, `backend/alembic/versions/`):** Alembic head `0008_demo_users` (`45` InnoDB tables). `demo_init.py` is idempotent and refuses protected `nexora_db` unless `NEXORA_ALLOW_PROTECTED_DEMO_INIT=1` or `--allow-protected-db` is set.

### ML Architecture
- **Historical UCI Dataset & Preprocessing (`backend/ml/src/preprocessing.py`):** Separates raw UCI Online Retail II rows into 4 streams; only positive gross sales (`Quantity > 0`, `Price > 0`, no `'C'` invoice) train historical demand models.
- **Leakage-Free Features (`backend/ml/src/feature_engineering.py`):** Zero-padded daily SKU series with shifted lags (`t-1`, `t-7`, `t-14`, `t-28`) and backward rolling windows.
- **Production & Experimental Models:** `7/15/30/90`-day `.joblib` models in `backend/ml/models/` served read-only via `prediction_service.py`; experimental Task 12 models isolated in `models_task12/` and `/api/v1/experimental/*`.
- **PIT Price Cache (`backend/ml/src/point_in_time_price.py`):** `load_index()` is read-only by default at startup and never overwrites canonical `pit_sku_price_history.json`; `rebuild_index()` is explicit.

---

## 3. Module Navigation Map (M01–M18 & SYS-01–SYS-04)

| ID | Module Name | Frontend Entrypoint | Key Components / Helpers | Backend API Routes | Core Backend Services | Primary Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **M01** | Product Management | `M01Page.tsx` | `CategorySection`, `ProductFormModal`, `UomConversionsModal` | `/api/v1/products*`, `/api/v1/categories*` | `product_service.py`, `category_service.py` | Catalog SKUs, categories, `INR` pricing, UoM conversions (`DDR-06`) |
| **M02** | Supplier Management | `M02Page.tsx` | `SupplierProductsPanel`, `m02Api.ts` | `/api/v1/suppliers*` | `supplier_service.py`, `supplier_product_service.py` | Vendors, `supplier_products` mappings, lead times (`DDR-01`/`07`) |
| **M03** | Customer Management | `M03Page.tsx` | `CustomerDetailDrawer`, `CustomerFormModal` | `/api/v1/customers*` | `customer_service.py` | Manual customer intake, contacts, active status (`EXCL-08`) |
| **M04** | Sales Management | `M04Page.tsx` | `m04Api.ts` | `/api/v1/sales*` | `sales_service.py`, `sales_reversal_service.py` | Separated UCI `GBP` vs operational `INR` sales & reversals |
| **M05** | Order Management | `M05Page.tsx` | `m05Api.ts` | `/api/v1/orders*` | `order_service.py`, `order_fulfillment_service.py` | Draft/confirm orders, stock reservation, partial/full fulfillment |
| **M06** | Business Intelligence | `BusinessIntelligenceView.tsx` | `BiCharts`, `KpiSummaryGrid`, `SkuRankingsTable` | `/api/v1/analytics/*` | `analytics_service.py` | KPI summaries, time-series, country breakdown, SKU velocity |
| **M07** | Seasonal Demand | `M07Page.tsx` | `m07Api.ts` | `/api/v1/intelligence/seasonality/*` | `seasonality_service.py` | Weekday, heatmap, monthly surge, and period comparisons |
| **M08** | Product Lifecycle | `ProductLifecycleView.tsx` | `LifecycleSettingsPanel`, `DiscontinueConfirmModal` | `/api/v1/intelligence/lifecycle/*`, `/api/v1/settings/lifecycle` | `lifecycle_service.py`, `lifecycle_state_service.py` | Lifecycle stages w/ hysteresis & explicit discontinuation |
| **M09** | Inventory Control | `M09Page.tsx` | `InventoryDetailPanel`, `m09Api.ts` | `/api/v1/inventory/*` | `inventory_control_service.py`, `inventory_foundation.py` | Live 5-metric stock master (`DDR-03`), thresholds |
| **M10** | Stock Movement | `M10Page.tsx` | `m10Api.ts` | `/api/v1/inventory/movements*` | `movement_service.py` | Immutable physical stock movement ledger |
| **M11** | Purchase Planning | `M11Page.tsx` | `m11Api.ts` | `/api/v1/purchase-orders*`, `/api/v1/simulator*` | `purchase_order_service.py`, `simulator_service.py` | What-if simulator, PO drafting, tiered approval (`DDR-09`), receipts |
| **M12** | Demand Forecasting | `M12Page.tsx` | `DemandForecastingView`, `ForecastHorizonChart`, `ModelMetricsPanel` | `/api/v1/forecast/*`, `/api/v1/m12/*` | `prediction_service.py`, `forecast_persistence_service.py`, `m12_b2b_service.py` | `7/15/30/90`d ML inference, B2B demand, quarantine |
| **M13** | Price & Revenue | `M13Page.tsx` | `services/m13Api.ts` | `/api/v1/intelligence/price-*`, `/revenue-contribution` | `price_revenue_service.py` | Observational price-quantity & revenue contribution (`EXCL-04`) |
| **M14** | Predictive Planner | `M14Page.tsx` | `PredictivePlannerView`, `PlannerKpiCards`, `SkuEvaluationModal` | `/api/v1/planner/*`, `/api/v1/inventory/recommend` | `planner_service.py`, `inventory_service.py` | Lead-time risk (`DDR-01`/`02`) & replenishment recommendations |
| **M15** | Anomaly Detection | `M15Page.tsx` | `services/m15Api.ts` | `/api/v1/intelligence/anomalies*` | `anomaly_service.py` | Statistical & rule-based anomaly scans & thresholds |
| **M16** | Return Intelligence | `M16Page.tsx` | `m16Api.ts` | `/api/v1/returns*`, `/api/v1/intelligence/returns/*` | `return_service.py` | Return intake (`excess_stock` vs `defective`/`damaged`), caps |
| **M17** | Billing & Finance | `M17Page.tsx` | `m17Api.ts` | `/api/v1/invoices*`, `/credit-notes*`, `/refunds*`, `/finance/*` | `finance_service.py` | `INR` invoices, idempotent payments, credit notes, refunds |
| **M18** | Shipping & Delivery | `M18Page.tsx` | `CreateShipmentModal`, `ShipmentDetailDrawer`, `m18Api.ts` | `/api/v1/shipping/*` | `shipping_service.py` | Pick lists, `1:N` split shipments (`DDR-05`), packing slips, labels |
| **SYS-01** | Workspace Selection | `WorkspaceSelectionPage.tsx` | `WorkspaceSwitcher`, `UserManagementPage.tsx` | `/api/v1/demo-users*` | `demo_user_service.py` | Page 1 selector, header switcher, `X-NEXORA-Workspace` provenance |
| **SYS-02** | History & Audit | `AuditHistoryPage.tsx` | `services/api/audit.ts` | `/api/v1/history*`, `/api/v1/audit*` | `audit_service.py` | Tier 1 `audit_logs` & Tier 2 `audit_outbox` diagnostics |
| **SYS-03** | Smart Alerts | `NotificationsPage.tsx` | `services/alertsApi.ts`, header bell in `DashboardLayout` | `/api/v1/alerts*` | `alert_service.py` | Actionable notifications w/ duplicate suppression |
| **SYS-04** | Reports & Export | `ReportsExportsPage.tsx` | `services/reportsApi.ts` | `/api/v1/reports*` | `report_service.py` | Paginated previews, formula-safe CSV/JSON exports, print |

---

## 4. Critical Architectural Invariants

1. **Demo-User Provenance vs. Real Authentication:** Workspace selection (`X-NEXORA-Workspace`) and `X-NEXORA-Demo-User` provide operational context and demonstration-level attribution only—no password login, JWT sessions, or cryptographic RBAC exist.
2. **Historical `GBP` vs. Operational `INR` (`DDR-04`):** Historical UCI records (2009–2011, `GBP`) and live operational MySQL records (`INR`) are strictly separated across `M04`, `M06`, `M07`, and `M13` and are never blended.
3. **PIT Cache Preservation:** `load_index()` never overwrites `pit_sku_price_history.json` during ordinary startup; only `rebuild_index()` regenerates it.
4. **Stock-Code Identity Resolution:** M08 lifecycle endpoints accept `?by=stock_code|id|auto` to prevent integer primary-key vs. `StockCode` collisions across historical and operational sources.
5. **M18 Row-Locking Concurrency:** Split-shipment creation locks order/fulfillment rows inside `SELECT ... FOR UPDATE` transactions to prevent overselling across concurrent sessions.
6. **Seed Idempotency & Protected DB Guard:** `demo_init.py` refuses writes to `nexora_db` unless `NEXORA_ALLOW_PROTECTED_DEMO_INIT=1` or `--allow-protected-db` is explicitly passed.
7. **Tier 1 / Tier 2 Audit Outbox:** Critical financial/inventory/shipping writes emit Tier 1 `audit_logs` atomically (rolling back on failure); background events retry via `audit_outbox`.

---

## 5. Important End-to-End Data Flows

1. **Product Catalog → Inventory (`M01` → `M09`/`M10`):**
   - Products created or imported in `M01` live in `products` (`categories` + `uom_conversions`), with historical UCI SKUs seeded at `0.00` (`Unpriced (Historical)`) and operational products priced in `INR`. Opening and ongoing stock levels live in `inventory` (`M09`), and every physical stock change appends an immutable row to `inventory_movements` (`M10`).
2. **Orders → Fulfillment (`M05` → `M09`/`M10`):**
   - Confirming a draft order in `M05` (`order_service.py`) increases `inventory.reserved_quantity` so `Available = Physical - Reserved` drops immediately. Physical stock is deducted only when an actual fulfillment batch (`order_fulfillments`) is recorded (`order_fulfillment_service.py`).
3. **Procurement → Receiving (`M11` → `M09`/`M10`):**
   - The Purchase Planning Simulator (`M11`, `simulator_service.py`) is stateless. Real purchase orders (`purchase_orders`) follow `draft` → `submitted` → human `approved` → `partially_received`/`received` (`purchase_order_service.py`). Only `approved` and `partially_received` POs contribute unreceived units to `Incoming Stock`; receiving goods increments `Physical Stock` and writes an `inventory_movements` entry.
4. **Sales → Finance (`M04` → `M17`):**
   - Realized operational sales (`M04`, `INR`) stay strictly separated from 2009–2011 UCI historical sales (`GBP`). Operational invoices, idempotent payments, credit notes, and refunds (`M17`, `finance_service.py`) reconcile against realized sales and fulfillment batches.
5. **Returns → Refunds & Credit Notes (`M16` → `M17`):**
   - Return intake (`M16`, `return_service.py`) caps returnable quantities against fulfilled/invoiced amounts, branches between `excess_stock` (restocked into `inventory`) and `defective`/`damaged` (quarantined/written off), and links credit notes/refunds in `M17`.
6. **Shipping → Fulfillment (`M18` → `M05`):**
   - Eligible fulfilled orders in `M18` (`shipping_service.py`) can be split across `1:N` shipments (`CreateShipmentModal`), locking order/fulfillment rows with `with_for_update()` inside an atomic transaction so concurrent sessions cannot oversell fulfilled quantities, and recording Tier 1 `M18_SHIPPING` audit logs.
7. **Historical Data → Forecasting (`online_retail_II.csv` → `M12`/`M14`):**
   - Raw UCI transactions are partitioned into 4 streams (`preprocessing.py`), daily zero-padded with shifted lags (`feature_engineering.py`), and trained chronologically into 4 `.joblib` models (`7/15/30/90` days). `prediction_service.py` loads them read-only at startup; `forecast_persistence_service.py` persists `model_runs`/`forecasts` for `M12` and `M14` lead-time risk evaluation.
8. **SKU Identity → Contextual Navigation (`M01`/`M08` → `RelatedModulesMenu`):**
   - Because historical UCI SKUs and database primary keys can collide as integers, `M08` lifecycle lookups pass `?by=stock_code` and `RelatedModulesMenu` / `EntityContextBanner` carry `entityType`, `entityId`, `sku`, and `returnTo` query parameters across `M01`–`M18`.
9. **Demo-User Selection → Request Provenance (`SYS-01` → `provenance.py`):**
   - Selecting a workspace card on `/` stores `nexora.workspace` and `nexora.demo_user` in `localStorage`. `apiRequest()` attaches `X-NEXORA-Demo-User` and `X-NEXORA-Workspace` headers, which `provenance.py` validates against persisted `demo_users` in MySQL (UI attribution only—never password auth or JWT RBAC).

---

## 6. Verified Development, Build & Test Commands

```powershell
# Backend dev server (from backend/)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Alembic current head (0008_demo_users)
.\.venv\Scripts\python.exe -m alembic heads

# Safe backend tests (destructive MySQL tests intentionally skipped by default)
.\.venv\Scripts\python.exe -m pytest tests/test_fresh_clone_bootstrap.py tests/test_m18_shipping.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_experimental_forecast.py -k "cache or pit" -v

# Frontend dev server, typecheck, Vitest suite & production build (from frontend/)
npm run dev
npx tsc --noEmit
npx vitest run
npm run build
```
