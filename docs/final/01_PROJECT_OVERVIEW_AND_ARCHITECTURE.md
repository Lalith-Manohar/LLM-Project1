# 01 — Project Overview and Architecture

## 1. Business Problem and Purpose
Retail operations teams often manage product catalogs, warehouse stock, supplier purchase orders, customer invoicing, returns, and demand forecasting in disconnected spreadsheets or isolated scripts. That fragmentation causes stockouts, unrecorded inventory adjustments, inconsistent lead-time risk estimates, currency mixing between historical benchmarks and local operations, and missing audit trails.

**NEXORA (AI-Powered Retail Management & Intelligence System)** addresses this by combining:
1. **Operational Retail Workflows (`M01`–`M05`, `M09`–`M11`, `M16`–`M18`):** Catalog, supplier lead times, customer directory, sales, orders with stock reservation and partial fulfilment, immutable stock movement ledgers, procurement simulation and purchase orders, returns, INR billing/refunds, and internal warehouse shipping.
2. **Business & Predictive Intelligence (`M06`–`M08`, `M12`–`M15`):** Historical vs. operational business intelligence (with strict GBP vs. INR currency isolation), seasonal calendars, product lifecycle classification (`DDR-08`), multi-horizon machine-learning (ML) demand forecasting (`7`, `15`, `30`, `90` days), observational price/revenue analytics, replenishment risk planning (`DDR-01`–`DDR-03`), and anomaly detection.
3. **Supporting System Capabilities (`SYS-01`–`SYS-04`):** Workspace context switching (`SYS-01`), centralized immutable audit logs and Tier 2 outbox diagnostics (`SYS-02`), deduplicated in-memory smart alerts (`SYS-03`), and paginated/printable reports with formula-safe CSV/JSON exports (`SYS-04`).

## 2. Four-Tier Architecture

```mermaid
flowchart TB
    UI["Frontend SPA (React 18 + TypeScript + Vite)\nPage 1: / (Workspace Selection) | Page 2: /dashboard\nHeader: X-NEXORA-Workspace + X-Correlation-ID"]
    API["FastAPI Backend (/api/v1)\n124 OpenAPI Paths | Pydantic v2 Validation\nProvenance, Business Services & Repositories"]
    ML["ML & Intelligence Engine\nScikit-learn + Joblib (.joblib read-only)\nUCI Historical CSV + PIT Price History JSON"]
    DB["MySQL 8.x (InnoDB) via SQLAlchemy 2.x + PyMySQL\nAlembic Migrations 0001–0007\nOperational Tables, audit_logs, audit_outbox"]
    Worker["CLI Outbox Worker (app.cli.outbox_worker)\nFOR UPDATE SKIP LOCKED + CAS Retries"]

    UI -->|"REST / JSON"| API
    API -->|"Inference & Lag Features"| ML
    API -->|"ACID Transactions"| DB
    Worker -->|"Drains audit_outbox -> audit_logs"| DB
```

### Architectural Layers and Responsibilities
- **Presentation Layer (`frontend/`):** React 18 Single-Page Application (SPA) using TypeScript, Tailwind CSS, and React Router v6. Strictly uses two primary routes (`/` workspace selector and `/dashboard` unified operational dashboard with consolidated tabs and an in-header workspace switcher). Communicates with FastAPI via a typed `apiClient` (`frontend/src/services/api/client.ts`) that sends `X-NEXORA-Workspace` and `X-Correlation-ID` headers.
- **API & Orchestration Layer (`backend/app/api/routes/` & `backend/app/schemas/`):** FastAPI routers mounted under `/api/v1` plus root probes (`/`, `/health`, `/ready`). Enforces Pydantic v2 schema validation, HTTP error mapping (`403`, `404`, `409`, `422`, `503`), and request provenance (`app/core/provenance.py`).
- **Business Service & Repository Layer (`backend/app/services/` & `backend/app/repositories/`):** Encapsulates deterministic domain invariants (five-metric inventory math, `DDR-01` supplier lead-time hierarchy, `DDR-08` lifecycle hysteresis, `DDR-09` PO approval governance, `DDR-10` Tier 1/Tier 2 auditing) inside caller-owned SQLAlchemy transactions.
- **Persistence & Background Worker Layer (`backend/app/models/`, `backend/alembic/`, `backend/app/cli/`):** SQLAlchemy 2.x ORM models targeting MySQL 8 InnoDB with Alembic migrations `0001`–`0007`. Tier 2 outbox events are drained by the standalone CLI worker (`python -m app.cli.outbox_worker`), while an in-process development worker remains disabled by default (`ENABLE_DEV_OUTBOX_WORKER = False`).
- **ML & Historical Intelligence Layer (`backend/ml/` & `backend/app/services/prediction_service.py`):** Loads pre-trained `.joblib` models read-only during FastAPI lifespan startup along with the processed UCI Online Retail II daily demand dataset and Point-in-Time (PIT) price history JSON. Never retrains inside synchronous HTTP requests.

## 3. Technology Stack (Grounded in Manifests)

| Layer | Technology | Declared Version (`requirements.txt` / `package.json`) | Verified Runtime |
| :--- | :--- | :--- | :--- |
| **Backend Web & Validation** | FastAPI, Uvicorn, Pydantic v2, Pydantic-Settings | `fastapi>=0.110.0,<1.0.0`, `uvicorn[standard]>=0.29.0,<1.0.0`, `pydantic>=2.6.0,<3.0.0`, `pydantic-settings>=2.2.0,<3.0.0` | Python `3.12.7` |
| **ORM & Database** | SQLAlchemy 2.x, PyMySQL, Cryptography, Alembic | `sqlalchemy>=2.0.0,<3.0.0`, `pymysql>=1.1.0,<2.0.0`, `cryptography>=42.0.0,<43.0.0`, `alembic>=1.13.0,<2.0.0` | SQLite 3 (tests); MySQL 8 target |
| **ML & Data Processing** | Pandas, NumPy, Scikit-learn, Joblib, OpenPyXL | `pandas>=2.2.0,<3.0.0`, `numpy>=1.26.0,<3.0.0`, `scikit-learn>=1.4.0,<2.0.0`, `joblib>=1.3.0,<2.0.0`, `openpyxl>=3.1.2,<4.0.0` | Active in Python virtual environment |
| **Backend Testing** | Pytest, pytest-timeout, HTTPX | `pytest>=8.0.0,<9.0.0`, `pytest-timeout>=2.3.0,<3.0.0`, `httpx>=0.27.0,<1.0.0` | `pytest` (`timeout = 30`) |
| **Frontend Core** | React, React DOM, React Router, TypeScript | `react ^18.3.1`, `react-dom ^18.3.1`, `react-router-dom ^6.30.1`, `typescript ^5.8.3` | Node `v24.21.0`, npm `11.19.0` |
| **Frontend Styling & Icons** | Tailwind CSS, PostCSS, Autoprefixer, Lucide React | `tailwindcss ^3.4.17`, `postcss ^8.5.3`, `autoprefixer ^10.4.21`, `lucide-react ^0.554.0` | Active in `frontend/` |
| **Frontend Build & Testing** | Vite, Vitest, Testing Library, JSDOM | `vite` (build `6.4.6`), `vitest ^3.2.4`, `@testing-library/react ^16.3.0`, `jsdom ^26.1.0` | `npm test`, `npm run build` |

## 4. Key Architectural Design Decisions
- **Non-Authentication Workspace Context:** Selecting a workspace (`store_manager`, `inventory_staff`, `purchase_manager`, `finance_staff`) sets UI navigation focus and `X-NEXORA-Workspace` provenance metadata. It is **not** user authentication or server-verified RBAC.
- **Currency & Source Isolation:** UCI historical baseline data (`GBP`, anchored to `2011-12-09`) is strictly separated from operational INR transactions (`INR`) across analytics (`M06`), seasonality (`M07`), lifecycle (`M08`), forecasting (`M12`), and reporting (`SYS-04`).
- **Dual-Tier Auditing (`DDR-10`):** Critical governance/financial/stock actions write synchronously to `audit_logs` (Tier 1 fail-closed rollback); high-volume CRUD/import actions write to `audit_outbox` inside the business transaction (Tier 2 outbox).
- **Explicit Exclusions (`EXCL-01`–`EXCL-08`):** No government E-Way bills, external carrier APIs, automated supplier PO dispatch, autonomous price markdowns, chatbots, market-basket mining, LP solvers, or UCI address scraping.

See also: [02 — Module Implementation & Integration Guide](02_MODULE_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md) | [03 — Database & Data Model Guide](03_DATABASE_AND_DATA_MODEL_GUIDE.md).
