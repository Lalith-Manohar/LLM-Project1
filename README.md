# NEXORA — AI-Powered Retail Management & Intelligence System

**NEXORA** is an integrated retail management platform combining operational retail workflows, inventory and supplier management, business intelligence, and multi-horizon machine-learning demand forecasting on a unified **MySQL 8** relational foundation.

---

## Standard Environment & Database Contract

- **Database Engine:** MySQL `8.0.16+` (`InnoDB`, `utf8mb4`, `utf8mb4_unicode_ci`)
- **Database Name:** `nexora_db` *(permanent application database)*
- **Schema Management:** Alembic migrations (`0001_stage1_foundation` $\rightarrow$ `0008_demo_users` head, `45` tables)
- **Application Startup:** `.\start.ps1`
- **Password Handling:** Secure hidden prompt (`Read-Host -AsSecureString`); **never stored on disk** (not in `.env`, JSON, YAML, logs, or browser `localStorage`)
- **Database Persistence:** Existing `nexora_db` tables and records are preserved across all restarts, terminal closures, and Windows reboots.

---

## Quickstart (Windows)

### Prerequisites
1. **Python 3.10+** (Python `3.11` or `3.12` recommended, added to `PATH`)
2. **Node.js LTS** (`v18+`, includes `npm`)
3. **MySQL Server 8.0.16+** (`MySQL80` Windows service running)

### Launch NEXORA
From the repository root:

```powershell
.\start.ps1
```

On every launch, `start.ps1`:
1. Verifies ML model binaries and processed demand datasets.
2. Verifies `MySQL80` is running.
3. Creates `backend\.venv` and installs `backend\requirements.txt` if missing; runs `npm install` in `frontend\` if `node_modules` is missing.
4. Prompts securely for your MySQL password (hidden input, in memory only).
5. Connects to `nexora_db` (creating it **only** if absent; never dropping or resetting existing data).
6. Runs `alembic upgrade head` safely for any pending migrations.
7. Starts FastAPI (`http://localhost:8000`) and React/Vite (`http://localhost:5173`), clears the in-memory password from the launcher, and stops only its own child processes when you exit.

If you prefer browser-based first-time configuration, start the backend and open `http://localhost:5173/setup`.

### Fresh Clone & Demo Data Initialization
After MySQL is running and migrations/baseline setup have completed (`.\start.ps1` or `alembic upgrade head` + `python -m app.services.setup_service`), populate the operational demo dataset idempotently from `backend/`:

*(Because `start.ps1` keeps `DB_PASSWORD` in memory only, a separate terminal needs `backend/.env` configured—via `http://localhost:5173/setup` or manually—or `DB_PASSWORD` set temporarily in that shell session:)*

```powershell
# Only needed if backend/.env does not store DB_PASSWORD:
$env:DB_PASSWORD = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString 'MySQL password')).Password

# Preview changes without writing (optional)
.\.venv\Scripts\python.exe -m app.seeds.demo_init --dry-run

# Standard operational demo (4 demo users, guest customer, 12 priced showcase SKUs, inventory, suppliers, customers, POs, orders, operational sales, invoices, shipments)
# Protected `nexora_db` requires explicit opt-in ($env:NEXORA_ALLOW_PROTECTED_DEMO_INIT="1" or --allow-protected-db):
.\.venv\Scripts\python.exe -m app.seeds.demo_init

# Optional: also run Stage B3 intelligence seeds (M12 forecasts, M08 lifecycle, M14 planner validation)
.\.venv\Scripts\python.exe -m app.seeds.demo_init --with-intelligence

# Clear session password if set above
Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue
```

- `demo_init` is idempotent, dependency-ordered, and safe to re-run without duplicating records or overwriting user-edited prices/users.
- Historical UCI dataset rows remain in `backend/ml/data/` and unpriced historical catalog SKUs (`current_unit_price = 0`) are displayed as `Unpriced (Historical)` rather than fabricated prices.

---

## Implemented Modules in This Release

| Module | Status | Backend Routes | Frontend View |
| :--- | :--- | :--- | :--- |
| **M01 Product Management** | Implemented | `/api/v1/products*`, `/api/v1/categories*` | `M01Page.tsx` |
| **M02 Supplier Management** | Implemented | `/api/v1/suppliers*` | `M02Page.tsx` |
| **M03 Customer Management** | Implemented (baseline) | `/api/v1/customers*` | `M03Page.tsx` |
| **M04 Sales Management** | Implemented | `/api/v1/sales*` | `M04Page.tsx` |
| **M05 Order Management** | Implemented | `/api/v1/orders*` | `M05Page.tsx` |
| **M06 Business Intelligence** | Implemented | `/api/v1/analytics/*` (UCI `GBP` + MySQL operational `INR`) | `BusinessIntelligenceView.tsx` |
| **M07 Seasonal Demand** | Implemented | `/api/v1/intelligence/seasonality/*` (UCI `GBP` + operational `INR`) | `M07Page.tsx` |
| **M08 Product Lifecycle** | Implemented | `/api/v1/intelligence/lifecycle/*` (`?by=stock_code`/`id`/`auto`), `/api/v1/settings/lifecycle` | `M08Page.tsx` |
| **M09 Inventory Control** | Implemented | `/api/v1/inventory/*` | `M09Page.tsx` |
| **M10 Stock Movement** | Implemented | `/api/v1/inventory/movements*` | `M10Page.tsx` |
| **M11 Purchase Planning** | Implemented | `/api/v1/purchase-orders*`, `/api/v1/simulator*` | `M11Page.tsx` |
| **M12 Demand Forecasting** | Implemented (CSV ML + MySQL forecasts) | `/api/v1/forecast/*` | `M12Page.tsx` |
| **M13 Price & Revenue** | Implemented | `/api/v1/intelligence/price-*`, `/api/v1/intelligence/revenue-contribution` | `M13Page.tsx` |
| **M14 Predictive Planner** | Implemented | `/api/v1/planner/*`, `/api/v1/inventory/recommend` | `M14Page.tsx` |
| **M15 Anomaly Detection** | Implemented | `/api/v1/intelligence/anomalies*` | `M15Page.tsx` |
| **M16 Return Intelligence** | Implemented | `/api/v1/returns*`, `/api/v1/intelligence/returns/*` | `M16Page.tsx` |
| **M17 Billing & Finance** | Implemented | `/api/v1/invoices*`, `/api/v1/credit-notes*`, `/api/v1/refunds*`, `/api/v1/finance/*` | `M17Page.tsx` |
| **M18 Shipping & Delivery** | Implemented (MySQL concurrency verified) | `/api/v1/shipping/*` | `M18Page.tsx` |
| **SYS-01 / SYS-02** | Implemented | Demo-user provenance (`/api/v1/demo-users`), Tier 1/2 Audit & `/api/v1/history*` | Workspace Switcher / `UserManagementPage.tsx` |
| **SYS-03 / SYS-04** | Implemented | `/api/v1/alerts*`, `/api/v1/reports*` (JSON/CSV/Print) | Header Bell / Reports |

> **Pricing & Data Notes:**
> - **Historical UCI vs. Operational INR:** The 5,105 UCI baseline SKUs are seeded with `current_unit_price = 0.00` (displayed in M01 as `Unpriced (Historical)`). Operational demo pricing (`INR`) is seeded for the 12 curated showcase SKUs via `demo_init` (`catalog_seed`).
> - **Demo Initialization vs. Intelligence Seeds:** `python -m app.seeds.demo_init` populates demo users, Walk-In Guest, showcase pricing, opening inventory, suppliers, customers, POs, orders, operational `INR` sales, invoices, and shipments. Optional `--with-intelligence` adds Stage B3 forecasts/lifecycle snapshots/planner validation (`alerts` DB persistence and `anomaly_events` remain empty unless triggered operationally).

---

## Testing & Verification

```powershell
# Backend (from backend\)
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m pytest tests/test_setup_wizard.py tests/test_m03_and_workflows.py tests/test_m02_suppliers.py tests/test_m04_sales.py tests/test_m05_orders.py tests/test_m06_analytics.py tests/test_m08_lifecycle.py -q

# Frontend (from frontend\)
npm run typecheck
npm test
npm run build
```

---

## Architecture & Developer Orientation

- **Frontend (`frontend/`):** React 18 + TypeScript + Vite 6 + Tailwind CSS (`Inter` & `JetBrains Mono` typography, `--nx-*` light/dark surfaces, indigo primary accent). Strictly two primary routes (`/` Workspace Selection and `/dashboard` Unified Dashboard) plus `/setup`.
- **Backend (`backend/`):** Python FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic (`0001_stage1_foundation` → `0008_demo_users`, 45 InnoDB tables), Tier 1/Tier 2 audit outbox, and `X-NEXORA-Demo-User`/`X-NEXORA-Workspace` provenance.
- **ML Engine (`backend/ml/`):** 4 pre-trained `.joblib` demand forecasting models (`7/15/30/90`d), leakage-free UCI CSV pipeline, and read-only PIT price cache (`pit_sku_price_history.json`).
- **Start Here:** See **[Codebase Guide](docs/CODEBASE_GUIDE.md)** for the full directory map, architectural invariants, and **M01–M18 / SYS-01–SYS-04** navigation table.

---

## Key Documentation
- **[Codebase Guide](docs/CODEBASE_GUIDE.md)** — Developer navigation guide & complete M01–M18 / SYS-01–SYS-04 module map.
- **[Developer Integration Guide](docs/DEVELOPER_INTEGRATION_GUIDE.md)** — Onboarding, shared DB architecture, M03 integration guide, and module rules.
- **[Database Schema](docs/DATABASE_SCHEMA.md)** — Canonical MySQL 8 schema & transaction invariants.
- **[API Documentation](docs/API_DOCUMENTATION.md)** — REST endpoint contracts.
- **[Frontend Guide](frontend/README.md)** — React + TypeScript + Vite SPA structure.
