# NEXORA — AI-Powered Retail Management & Intelligence System

**NEXORA** is an integrated retail management platform combining operational retail workflows, inventory and supplier management, business intelligence, and multi-horizon machine-learning demand forecasting on a unified **MySQL 8** relational foundation.

---

## Standard Environment & Database Contract

- **Database Engine:** MySQL `8.0.16+` (`InnoDB`, `utf8mb4`, `utf8mb4_unicode_ci`)
- **Database Name:** `nexora_db` *(permanent application database)*
- **Schema Management:** Alembic migrations (`0001_stage1_foundation` $\rightarrow$ `0007_shipping` head, `44` tables)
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
From `D:\Nexora\NEXORA-FINAL`:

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

---

## Implemented Modules in This Release

| Module | Status | Backend Routes | Frontend View |
| :--- | :--- | :--- | :--- |
| **M01 Product Management** | Implemented | `/api/v1/products*`, `/api/v1/categories*` | `M01Page.tsx` |
| **M02 Supplier Management** | Implemented | `/api/v1/suppliers*` | `M02Page.tsx` |
| **M03 Customer Management** | Implemented (baseline) | `/api/v1/customers*` | `M03Page.tsx` |
| **M04 Sales Management** | Implemented | `/api/v1/sales*` | `M04Page.tsx` |
| **M05 Order Management** | Implemented | `/api/v1/orders*` | `M05Page.tsx` |
| **M06 Business Intelligence** | Implemented | `/api/v1/analytics/*` | `BusinessIntelligenceView.tsx` |
| **M07 Seasonal Demand** | Implemented | `/api/v1/intelligence/seasonality/*` | `M07Page.tsx` |
| **M08 Product Lifecycle** | Implemented | `/api/v1/intelligence/lifecycle/*`, `/api/v1/settings/lifecycle` | `M08Page.tsx` |
| **M09 Inventory Control** | Implemented | `/api/v1/inventory/*` | `M09Page.tsx` |
| **M10 Stock Movement** | Implemented | `/api/v1/inventory/movements*` | `M10Page.tsx` |
| **M11 Purchase Planning** | Implemented | `/api/v1/purchase-orders*`, `/api/v1/simulator*` | `M11Page.tsx` |
| **M12 Demand Forecasting** | Partial | `/api/v1/forecast/*` | `M12Page.tsx` |
| **M13 Price & Revenue** | Implemented | `/api/v1/intelligence/price-*`, `/api/v1/intelligence/revenue-contribution` | `M13Page.tsx` |
| **M14 Predictive Planner** | Partial | `/api/v1/planner/*`, `/api/v1/inventory/recommend` | `M14Page.tsx` |
| **M15 Anomaly Detection** | Not Developed | — | `M15Page.tsx` (`<ModulePlaceholder />`) |
| **M16 Return Intelligence** | Implemented | `/api/v1/returns*`, `/api/v1/intelligence/returns/*` | `M16Page.tsx` |
| **M17 Billing & Finance** | Implemented | `/api/v1/invoices*`, `/api/v1/credit-notes*`, `/api/v1/refunds*`, `/api/v1/finance/*` | `M17Page.tsx` |
| **M18 Shipping & Delivery** | Implemented | `/api/v1/shipping/*` | `M18Page.tsx` |
| **SYS-01 / SYS-02** | Implemented | Workspace context & Tier 1/2 Audit (`audit_service.py`) | Workspace Switcher |
| **SYS-03 / SYS-04** | Partial | `Alert` ORM & per-module exports (unified `/alerts` & `/reports` pending) | Header Bell / Local Exports |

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

## Key Documentation
- **[Developer Integration Guide](docs/DEVELOPER_INTEGRATION_GUIDE.md)** — Onboarding, shared DB architecture, M03 integration guide, and module rules.
- **[Database Schema](docs/DATABASE_SCHEMA.md)** — Canonical MySQL 8 schema & transaction invariants.
- **[API Documentation](docs/API_DOCUMENTATION.md)** — REST endpoint contracts.
- **[Frontend Guide](frontend/README.md)** — React + TypeScript + Vite SPA structure.
