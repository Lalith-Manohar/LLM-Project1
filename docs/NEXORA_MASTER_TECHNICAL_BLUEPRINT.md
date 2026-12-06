# NEXORA — Master Technical Blueprint

- **Repository:** Lalith-Manohar/LLM-Project1
- **Source baseline:** main at eca18aff4c436fa81868a45d9786e1a97196da0c
- **Prepared:** 7 December 2026
- **Companion:** [Implementation Status Reconciliation](IMPLEMENTATION_STATUS_RECONCILIATION.md) and [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md)

## 1. Executive overview

NEXORA is a modular retail operations and business-intelligence platform. It connects catalog management, suppliers, customers, sales, orders, inventory, procurement, demand forecasting, product lifecycle, returns, finance and shipping through a shared backend and relational database. Its intelligence layer uses historical retail transactions to estimate demand at multiple horizons and combines demand with operational stock and supplier lead-time information to support replenishment decisions.

NEXORA is a **human-governed decision-support system**. Recommendations, forecasts and alerts help staff make decisions; they do not autonomously dispatch purchase orders, alter prices or communicate with external carriers.

The repository contains a Python/FastAPI backend, React 18 + TypeScript frontend, MySQL 8 / InnoDB persistence managed by Alembic, Python ML pipeline and production model artifacts, 18 core modules (M01–M18), four supporting capabilities (SYS-01–SYS-04), demo initialization scripts and automated tests.

## 2. Problem statement and objectives

Retail systems often separate catalog, stock, procurement, orders, sales, returns and finance. This fragmentation makes it difficult to trace a stock decision back to demand, supplier lead time, purchase approval and fulfillment. NEXORA aims to provide a coherent operational model with intelligence embedded in the workflow.

Engineering objectives:
1. Maintain consistent product, supplier, customer and transaction records.
2. Represent physical stock, reservations, availability and incoming purchase quantities distinctly.
3. Preserve traceable order, fulfillment, movement, return, invoice, credit and refund lifecycles.
4. Use empirical historical retail demand for multi-horizon forecasting.
5. Keep historical analytical data separate from current operational transactions and currencies.
6. Convert demand and stock signals into explainable risk/replenishment recommendations.
7. Support operational workspaces and provenance-aware records.
8. Provide audit, alert and reporting capabilities with explicit coverage boundaries.
9. Preserve human review and approval for consequential purchasing and lifecycle actions.

## 3. Scope and exclusions

**In scope:** product/category catalog and UoM handling; supplier records and supplier-product terms; customer intake; sales and orders; inventory balances, reservations, movements and receipts; purchase planning and approvals; analytics, seasonality and lifecycle intelligence; multi-horizon forecasting and predictive replenishment; anomaly detection; returns; billing/finance; internal shipping; workspace context; audit, alerts and reports.

**Explicitly excluded:** government e-way bill generation or statutory tax-portal integration; external shipping carrier APIs; automatic supplier order dispatch or automated vendor messaging; autonomous price markdowns; conversational AI chatbot or natural-language POS; market-basket/purchase-affinity mining; complex multi-supplier optimization solvers; automated customer-address scraping.

## 4. High-level architecture

NEXORA follows a modular-monolith architecture: one frontend application, one FastAPI application, shared domain services and one relational database. ML inference is performed by Python services called from the backend.

~~~mermaid
flowchart TB
  UI[React 18 + TypeScript SPA] -->|HTTP / JSON| ROUTES[FastAPI routers]
  ROUTES --> DOMAIN[Domain services / repositories]
  DOMAIN --> DB[(MySQL 8 / InnoDB)]
  ROUTES --> MLAPI[Forecast and planner services]
  MLAPI --> HIST[UCI historical data]
  MLAPI --> MODELS[Production joblib artifacts]
  MLAPI --> DB
~~~

Request lifecycle: user selects a demo workspace; React attaches relevant provenance headers; FastAPI validates input with Pydantic; domain services apply rules and coordinate transactions; forecasting services use historical features and model artifacts; JSON responses return to the UI. The browser does not execute Python model files.

## 5. Technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React 18, TypeScript 5 | Component UI and typed state/contracts |
| Build/routing | Vite, React Router v6 | Development/build and SPA navigation |
| Styling/icons | Tailwind CSS, Lucide React | UI styling and iconography |
| Frontend tests | Vitest, Testing Library, JSDOM | Component/behavior tests |
| Backend | Python, FastAPI, Pydantic v2 | REST API, validation and business logic |
| Persistence | SQLAlchemy 2.x, Alembic, PyMySQL | ORM, migrations and MySQL driver |
| Database | MySQL 8 / InnoDB | Durable operational records and transactions |
| ML | pandas, NumPy, scikit-learn, joblib | Processing, features, training and inference |
| Backend tests | pytest, HTTPX | Unit and API integration tests |

Dependency declarations are in backend/requirements.txt and frontend/package.json. Exact installed versions depend on the environment; do not infer them from minimum dependency ranges.

## 6. Frontend architecture

The frontend repository guide describes / for workspace selection, /dashboard and module routes for the unified operational dashboard, and /setup for local first-time database setup.

Main responsibilities: app/router startup and setup gate; contexts for workspace/demo-user and theme state; centralized API client for URL resolution, headers and normalized errors; dashboard shell with header/sidebar/workspace switcher; feature folders with pages, views, hooks, services, types and components; shared tables, forms, dialogs, badges and loading/empty/error states.

Feature API services should use the shared API client. It resolves the API base URL for local development and supported proxy scenarios, attaches demo-user context, and normalizes unsuccessful responses into typed API errors.

**Workspace context is not authentication.** Workspace selection is not password login, JWT session management or proof of real-world identity. Frontend module filtering is not a security boundary. Backend provenance checks provide consistency for demo-user/workspace context, not comprehensive production RBAC.

| Group | Modules | Responsibility |
|---|---|---|
| Retail foundation | M01–M05 | Catalog, suppliers, customers, sales and orders |
| Business intelligence | M06–M08 | Analytics, seasonality and product lifecycle |
| Inventory & procurement | M09–M11 | Stock control, movements and purchase planning |
| AI & predictive intelligence | M12–M15 | Forecasting, price/revenue analysis, planner and anomaly detection |
| Business operations | M16–M18 | Returns, finance and shipping |
| Supporting capabilities | SYS-01–SYS-04 | Workspace, audit, alerts and reports |

## 7. Backend architecture

FastAPI composes routers from backend/app/api/routes/__init__.py. The current registry includes setup, production forecasting, M12 forecasting/quarantine, M14 planner, experimental forecasting, inventory, categories, customers, demo users, products, suppliers, sales, orders, purchase orders, procurement settings, simulator, analytics, intelligence, anomalies/settings, alerts, audit, reports, lifecycle/settings, seasonality, returns/intelligence, finance subdomains/settings and shipping.

Layering: API routes handle HTTP and dependencies; Pydantic schemas validate payloads; services own domain rules and transaction boundaries; repositories/ORM handle persistence; core infrastructure handles configuration and provenance; CLI/workers handle explicit background/operational tasks.

Common HTTP categories include 400 invalid operation, 403 context/route restriction, 404 not found, 409 conflict, 422 validation, 500 unexpected error and 503 dependency/readiness unavailable. Exact status and response body are endpoint-specific.

## 8. Database architecture

The project targets MySQL 8 with InnoDB and utf8mb4. Alembic manages schema changes. The root README reports migration head 0008_demo_users and 45 tables.

~~~mermaid
flowchart LR
 A[0001 foundation] --> B[0002 shared config and parties] --> C[0003 orders and movements] --> D[0004 sales and procurement] --> E[0005 intelligence and alerts] --> F[0006 finance and returns] --> G[0007 shipping] --> H[0008 demo users]
~~~

Main data domains: catalog (products, categories, UoM); parties (suppliers, supplier-product terms, customers); orders/sales (orders, lines, fulfillment, transactions); inventory (balances, movements, settings); procurement (POs, lines, receipts); intelligence (forecasts, model runs, observations/quarantine, lifecycle, anomalies, alerts); finance (invoices, payments, credit notes, refunds); returns/shipping; governance (demo users, audit logs/outbox, operational settings).

Migrations define actual schema evolution. The schema specification describes relational design and invariants, but deployed structure must be checked against migrations and SQLAlchemy metadata.

Integrity principles: preserve parent-child consistency with foreign keys; use transactions for multi-record changes; apply row locks and deterministic lock order where concurrency requires them; preserve movement/ledger history; use idempotency/uniqueness constraints where needed; preserve financial snapshots and compensating records; do not equate empty optional intelligence tables with missing code.

### Five inventory metrics

- **Physical:** recorded on-hand quantity.
- **Reserved:** quantity committed to confirmed orders but not yet fulfilled.
- **Available:** physical minus reserved.
- **Incoming:** qualifying quantities from approved/open purchase orders under defined rules.
- **Projected available:** available plus incoming.

Exact PO-state inclusion and movement rules belong to the relevant service/schema contracts. Avoid reimplementing these calculations independently in frontend views.

## 9. Historical and operational data separation

UCI Online Retail II is the historical analytical foundation. It represents older transactions (2009–2011) and GBP values. Operational demo/current retail activity is stored in MySQL and uses INR.

Historical transactions support demand patterns, seasonality and model inference. Operational records support current catalog, stock, orders, procurement, sales, finance and fulfillment. Historical GBP revenue must not be presented as current INR revenue. A historical catalog row with no current operational price is not a free product; the UI labels it “Unpriced (Historical)”. A CSV inference path does not imply a full historical transaction import into MySQL.

Production model artifacts support 7-, 15-, 30- and 90-day horizons. Do not retrain or replace them without an explicitly approved ML change and reproducible evaluation.

## 10. Machine-learning architecture

Production path: read historical UCI data; clean and classify transaction streams; aggregate daily SKU demand; build calendar, lag and rolling features without target leakage; train/evaluate horizon-specific models offline; serialize model artifacts and metadata; load artifacts into backend inference service; expose forecasts through FastAPI; render in M12 and consume demand signals in M14.

The production baseline supports cumulative demand forecasts over 7, 15, 30 and 90 days. The models are direct multi-horizon estimators rather than recursively chaining one-day predictions.

Task 12 and comparative/macro model paths are separate from production. Experimental failures must not be presented as production failures, and experimental artifacts must not silently replace production models.

M12 answers “what demand may occur?” M14 combines demand with stock position and supplier lead-time information to classify replenishment risk. Categories include CRITICAL, ELEVATED, SAFE and UNAVAILABLE where defined by the service contract. Missing supplier lead time must not be invented.

Reproducibility: do not overwrite model binaries or point-in-time feature metadata casually; record dataset provenance/model version for approved retraining; use chronological evaluation; do not fabricate history; keep experimental and production paths separate.

## 11. Module-by-module functional architecture

### M01 — Product Management
Maintains SKU catalog, categories, operational prices and UoM conversions. Historical baseline SKUs without current prices are represented as unpriced historical catalog entries.

### M02 — Supplier Management
Maintains supplier profiles and supplier-product terms such as lead time and purchasing conditions. This mapping is important to M11/M14; audit coverage for every supplier CRUD path is not complete.

### M03 — Customer Management
Supports manual customer intake, status management and protected walk-in guest baseline. Customer details are manually supplied; automated address scraping is excluded.

### M04 — Sales Management
Separates historical UCI sales analysis from operational sales transactions. Reversals are represented through traceable compensating workflows.

### M05 — Order Management
Manages order drafting, confirmation, stock reservation, partial/full fulfillment and cancellation. Reservation and fulfillment remain distinct from realized sales.

### M06 — Business Intelligence
Provides KPI summaries, time-series analytics, SKU rankings and comparisons. Historical GBP and operational INR streams remain distinguishable.

### M07 — Seasonal Demand
Provides monthly and weekday demand pattern views to identify recurring demand variation.

### M08 — Product Lifecycle Intelligence
Classifies products across lifecycle stages and supports review/settings and manual discontinuation. Current code includes stock-code/ID lookup selection. A documented distinction remains between the route's hybrid repository path and SQLAlchemy-backed paths used by seeds/tests.

### M09 — Inventory Control
Provides stock position, availability, incoming/projected metrics and controlled stock adjustments.

### M10 — Stock Movement Tracking
Exposes traceable inventory movement history so users can understand how balances changed.

### M11 — Purchase Planning
Supports what-if simulation, PO drafting, submission, approval/escalation and receiving. It does not automatically dispatch supplier orders.

### M12 — Demand Forecasting
Provides production multi-horizon demand predictions and related persistence/metadata paths. Offline training remains separate from HTTP inference.

### M13 — Price & Revenue Intelligence
Provides observational price/revenue analysis. It does not autonomously markdown products.

### M14 — Predictive Planner
Combines forecast, stock and supplier lead-time context to rank/classify replenishment needs and hand off to purchase planning. It does not autonomously place orders.

### M15 — Anomaly Detection
Supports anomaly scans and settings across relevant operational/intelligence signals. Empty event tables may mean no qualifying anomaly has been generated.

### M16 — Return Intelligence
Supports customer return intake, reasons/disposition and return analytics. Return handling must preserve financial and inventory consistency.

### M17 — Billing & Finance
Supports invoices, payments, credit notes, refunds and reconciliation. Financial history should use immutable snapshots and compensating records where required.

### M18 — Shipping & Delivery
Supports internal pick lists, packing slips, dispatch labels and split shipments with status/event history. External carrier integrations are excluded. Its dedicated MySQL concurrency acceptance is recorded as passing 7/7 on MySQL 8.0.46 / InnoDB.

### SYS-01 — Workspace Selection
Provides four demonstration workspace contexts and the workspace switcher. It is not full authentication or RBAC.

### SYS-02 — Centralized History & Audit
Provides audit history and outbox-oriented processing. Coverage is not universal; some MySQL-specific worker locking behavior and manual dead-letter replay remain limited.

### SYS-03 — Smart Alerts
Provides operational alert views and acknowledge/resolve actions. Some event publication paths are in-memory; do not assume all alert sources persist identically.

### SYS-04 — Reports & Export
Provides report previews and CSV/JSON export workflows. Formula-safe export behavior is an important integrity requirement.

## 12. Cross-module business flows

~~~mermaid
flowchart TD
 P[M01 Product + M02 Supplier terms] --> I[M09 Stock position]
 I --> F[M12 Demand forecast] --> PL[M14 Risk evaluation]
 PL --> SIM[M11 Purchase planning] --> PO[Human review and approval]
 PO --> GR[Goods receipt] --> MOV[M10 Inventory movement / updated stock]
~~~

~~~mermaid
sequenceDiagram
 participant U as User
 participant O as M05 Orders
 participant I as Inventory
 participant S as M18 Shipping
 U->>O: Draft and confirm order
 O->>I: Reserve stock
 U->>O: Fulfill quantities
 O->>S: Create shipment
 S->>S: Record shipment items and events
 S-->>U: Pick/pack/dispatch status
~~~

~~~mermaid
flowchart LR
 SALE[Sale / Invoice] --> RET[M16 Return intake]
 RET --> DISP[Return disposition] --> CREDIT[M17 Credit note]
 CREDIT --> REFUND[Refund payout when applicable]
 CREDIT --> REC[Finance reconciliation]
~~~

These diagrams describe connected business flows. Exact transaction boundaries, eligibility rules and state transitions are defined by services and schema constraints.

## 13. API surface and conventions

The API is versioned under /api/v1. The route registry is the source for mounted routers. The detailed API reference contains endpoint descriptions and schemas, but its opening implementation-status snapshot is historical and superseded by current source/reconciliation.

General conventions: JSON request/response payloads; Pydantic validation; HTTP status codes for success, validation, context/authorization errors, conflicts and readiness; demo-user/workspace provenance headers where required; health/readiness endpoints; no direct browser-to-MySQL connection.

For exact paths, query parameters, request schemas and response fields, inspect backend/app/api/routes and backend/app/schemas, then reconcile the API reference.

## 14. Bootstrap and local operations

The root README documents the Windows launcher .\start.ps1. It checks prerequisites, installs missing dependencies, securely prompts for the MySQL password, applies migrations and starts backend/frontend processes.

Demo initialization commands, run from backend:

~~~powershell
python -m app.seeds.demo_init --dry-run
python -m app.seeds.demo_init
python -m app.seeds.demo_init --with-intelligence
~~~

Dry-run previews changes. Standard initialization populates operational demo records. Optional intelligence initialization adds forecast/lifecycle/planner validation records. These paths are separate from a full UCI historical import.

The populated application database is protected data. Destructive tests, reset scripts and downgrade experiments belong only on a disposable isolated test database. Before destructive testing, confirm the active database explicitly. Never place real credentials or database URLs in docs, screenshots or commits.

## 15. Testing and verification strategy

Use layered evidence: unit tests for domain calculations and features; API tests for route contracts and validation; database integration tests identifying SQLite vs MySQL; concurrency tests using separate sessions/connections and persisted-state assertions; frontend Vitest/Testing Library; TypeScript and production build checks; browser acceptance for visible workflows, network requests and console errors.

Do not collapse these into a generic “all tests pass” statement. Report exact command, commit, environment, counts and known skips/failures. M18's MySQL report is valid evidence for M18 only, not blanket proof for all locking paths.

## 16. Known limitations and engineering risks

1. Workspace/demo-user context is not identity-backed authentication or comprehensive RBAC.
2. SYS-02 audit instrumentation is not universal across all domain paths.
3. Some M08 route behavior uses a hybrid repository path while SQLAlchemy-backed lifecycle paths exist for other workflows.
4. MySQL advisory-lock behavior in M12/M14 and SKIP LOCKED behavior in SYS-02 need their own evidence.
5. Some alert publishers use in-memory paths.
6. Full UCI historical import is not implied or required for standard demo setup.
7. Large portfolio refresh operations may have synchronous performance limits.
8. Empty optional intelligence tables should be interpreted against their seed/trigger path.
9. Detailed API/schema/feature documents contain historical status snapshots requiring full row-level audit.

See [Known Issues & Future Work](final/07_KNOWN_ISSUES_LIMITATIONS_AND_FUTURE_WORK.md), [Implementation Status Reconciliation](IMPLEMENTATION_STATUS_RECONCILIATION.md) and [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md).

## 17. Reconstruction guide

1. Read the root README and this blueprint.
2. Read backend/app/main.py and backend/app/api/routes/__init__.py for app and route composition.
3. Read backend/app/core/config.py, provenance and database session modules.
4. Trace one vertical slice end-to-end: frontend page → feature API service → FastAPI route → service → ORM model/repository → migration.
5. Trace M12 separately: historical source → preprocessing/features → model artifact → prediction service → forecast route → frontend.
6. Read migrations 0001 through 0008 in order and compare them with ORM models.
7. Read feature-specific tests before changing business rules.
8. Use the isolated test database for integration/concurrency tests.
9. Run frontend typecheck, tests and build after frontend changes.
10. Update relevant technical docs and the conflict register whenever behavior changes.

## 18. Documentation and implementation authority

| Question | Primary authority |
|---|---|
| What is mounted as an API? | backend/app/api/routes/__init__.py and route modules |
| What does an endpoint accept/return? | Pydantic schemas and route tests |
| What tables/constraints exist? | Alembic migrations and SQLAlchemy metadata |
| What does the UI render? | React routes, feature components and workspace module configuration |
| What business rule is enforced? | Domain service implementation and tests |
| What ML artifact is used? | Production model directory, metadata and prediction service |
| What has been verified? | Exact test/acceptance record with commit and environment |
| What is planned or excluded? | Approved technical blueprint and decision records |

## 19. References

- [Project Overview](PROJECT_OVERVIEW.md)
- [Implementation Status Reconciliation](IMPLEMENTATION_STATUS_RECONCILIATION.md)
- [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md)
- [API Documentation](API_DOCUMENTATION.md)
- [Database Schema](DATABASE_SCHEMA.md)
- [ML Documentation](ML_DOCUMENTATION.md)
- [Technical Decisions](TECHNICAL_DECISIONS.md)
- [Application Functionality & System Workflow Guide](NEXORA%20%E2%80%94%20Application%20Functionality%20%26%20System%20Workflow%20Guide.md)
- [M18 MySQL Acceptance Test](M18_MYSQL_ACCEPTANCE_TEST.md)
- [Submission Presentation Guide](SUBMISSION_PRESENTATION_GUIDE.md)