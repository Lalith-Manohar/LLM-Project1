# 01 — Project Walkthrough and Technology Explanations

## A. Project Walkthrough (For Demonstration & Defense)

### 1. The Business Problem & Proposed Solution
Small and mid-sized retail operations often track inventory in spreadsheets, create purchase orders manually, and run demand forecasts in standalone notebooks. When these steps are disconnected:
- Staff cannot tell how much stock is **physically on shelves** versus **already reserved** for confirmed orders or **incoming** on approved purchase orders.
- Historical sales benchmarks (such as 2009–2011 UK online retail data in `GBP`) get mixed with current store operations (in `INR`), distorting revenue and forecasts.
- Stock adjustments, cancellations, and refunds happen without an immutable audit trail.

**NEXORA** solves this by uniting **18 operational and intelligence modules** (`M01`–`M18`) plus **4 supporting capabilities** (`SYS-01`–`SYS-04`) behind a single two-page React SPA (`/`, `/dashboard`), a FastAPI REST backend (`/api/v1`), a Scikit-learn demand-forecasting engine, and a MySQL 8 relational schema.

### 2. Overall Four-Tier Architecture
1. **Frontend SPA (`frontend/`):** React 18 + TypeScript + Vite + Tailwind CSS. Users pick one of four operational workspaces on `/` (`Store Manager (Admin)`, `Inventory Staff`, `Purchase Manager`, `Finance Staff`) and work inside `/dashboard`.
2. **Backend API (`backend/app/api/routes/`, `services/`, `repositories/`):** FastAPI + Pydantic v2 validates inputs, enforces deterministic business rules, and manages database transactions.
3. **ML Intelligence Engine (`backend/ml/` & `prediction_service.py`):** Loads pre-trained `.joblib` models read-only at startup to forecast `7`, `15`, `30`, and `90`-day demand without retraining during HTTP requests.
4. **Relational Persistence (`backend/app/models/`, `alembic/`):** SQLAlchemy 2.x ORM targeting MySQL 8 InnoDB with Alembic migrations `0001`–`0007`, Tier 1 `audit_logs`, and Tier 2 `audit_outbox`.

### 3. End-to-End Business Workflow Example (Stock Alert → Purchase → Sale → Billing → Shipping)
1. **Forecast & Risk (`M12` + `M14`):** `M12` forecasts 30-day SKU demand (`300` units = `10/day`). `M14` looks up `M09` Available Stock (`10` units) and `M02` supplier lead time (`7` days), computes `Lead-Time Demand = 70` and `Threshold = 70 × 1.20 = 84`, and flags `CRITICAL`.
2. **Procurement (`M11`):** Purchase Manager simulates a reorder quantity, creates a draft Purchase Order, submits it, and gets it approved (`approved` POs add to `Incoming Stock`). When goods arrive, `POST /api/v1/purchase-orders/{id}/receive` increases `Physical Stock` and appends an immutable `inventory_movements` row (`M10`).
3. **Order & Fulfilment (`M05` → `M04`):** A customer order is confirmed (increasing `Reserved Stock`, reducing `Available Stock`) and fulfilled (`order_fulfillments` deducts `Physical` and `Reserved` stock and creates a realized INR `Transaction` in `M04`).
4. **Billing & Shipping (`M17` & `M18`):** `M17` issues an immutable INR `Invoice` and records an idempotent `Payment`; `M18` creates a warehouse pick list and internal `Shipment` (`pending` → `packed` → `dispatched` → `delivered`).
5. **Audit (`SYS-02`):** Every critical step writes a Tier 1 `AuditLog` row in the same transaction, viewable in `AuditHistoryPage` by Store Manager.

---

## B. Technology Explanations

| Technology | What It Does | Why Used in NEXORA | Where It Appears |
| :--- | :--- | :--- | :--- |
| **React 18 + TypeScript** | Component-based UI with static type checking | Catches API contract mismatches at build time (`tsc && vite build`) across 18 feature views | `frontend/src/features/*`, `frontend/src/system/*` |
| **Vite + Tailwind CSS** | Fast frontend bundler and utility-first CSS | Rapid UI development and clean responsive tables/modals | `frontend/vite.config.ts`, `frontend/package.json` |
| **React Router v6** | Client-side routing | Enforces the two-page (`/`, `/dashboard`) navigation structure | `frontend/src/app/`, `frontend/src/pages/` |
| **Vitest + Testing Library** | Frontend unit/integration test runner | Verifies UI states, workspace scoping, and API calls with mocked `apiClient` | `frontend/tests/*.test.tsx` (24 files, 86 tests) |
| **FastAPI + Uvicorn** | Python async/sync REST framework and ASGI server | Automatic OpenAPI `/docs`, Pydantic validation, clean dependency injection | `backend/app/main.py`, `backend/app/api/routes/` |
| **Pydantic v2** | Strict schema validation & serialization | Validates bounds, `Decimal` precision, and request/response shapes | `backend/app/schemas/*.py` |
| **SQLAlchemy 2.x + PyMySQL** | Python ORM and MySQL driver | Typed models (`Mapped[...]`), explicit caller-owned transactions, SQLite testability | `backend/app/models/*.py`, `backend/app/db/session.py` |
| **Alembic** | Database schema migration tool | Versioned, reversible DDL across `0001`–`0007` | `backend/alembic/versions/*.py` |
| **Pandas, NumPy, Scikit-learn, Joblib** | Data processing and ML inference | Builds leakage-free lag features and serves pre-trained `.joblib` demand models read-only | `backend/ml/`, `backend/app/services/prediction_service.py` |
| **Pytest** | Backend test framework | Runs isolated SQLite unit/API/seed tests (`timeout = 30`) | `backend/tests/*.py`, `pytest.ini` |

See also: [02 — Module-by-Module Learning Notes](02_MODULE_BY_MODULE_LEARNING_NOTES.md) | [03 — Code Flows & Database Viva Prep](03_CODE_FLOWS_AND_DATABASE_VIVA.md).
