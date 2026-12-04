# NEXORA — AI-Powered Retail Management & Intelligence System

**NEXORA** is an integrated retail management platform combining operational retail workflows, inventory and supplier management, business intelligence, and multi-horizon machine-learning demand forecasting on a unified **MySQL 8** relational foundation.

---

## Current Release Status (5 December 2026)

PR [#12](https://github.com/Lalith-Manohar/LLM-Project1/pull/12) is merged into `main` (merge commit `bc0f9f8`); the subsequent M07 implementation is also present on `main` (`73392a5`). The current module status, five-group/eleven-tab navigation, contextual entity navigation, API notes, and verification record are maintained in [Current Implementation & Release Status](docs/IMPLEMENTATION_STATUS_2026-12-05.md).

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

## Current Module Status

| Module | Registry status | Notes |
| :--- | :--- | :--- |
| M01 Product Management | Completed | Product/catalog workflow |
| M02 Supplier Management | Partial | Supplier directory and API integration |
| M03 Customer Management | Partial | Customer directory, detail, spending summary and status |
| M04 Sales Management | Completed | Existing sales workflow |
| M05 Order Management | Completed | Existing order workflow |
| M06 Business Intelligence | Completed | BI workflow |
| M07 Seasonal Demand Calendar | Completed | Weekday, heatmap, monthly, and period-comparison views |
| M08 Product Lifecycle Intelligence | Completed | Lifecycle workflow |
| M09 Inventory Control | Completed | Inventory workflow |
| M10 Stock Movement Tracking | Completed | Movement workflow |
| M11 Purchase Planning Simulator | Completed | Purchase-planning workflow |
| M12 Demand Forecasting | Partial | Multi-horizon forecasting; remaining target scope |
| M13 Price & Revenue Intelligence | Placeholder | Not implemented |
| M14 Predictive Planner | Partial | Planner workflow; remaining target scope |
| M15 Anomaly Detection | Placeholder | Not implemented |
| M16 Return Intelligence | Placeholder | Not implemented |
| M17 Billing & Finance | Placeholder | Not implemented |
| M18 Shipping & Delivery | Placeholder | Not implemented |

The exact registry classifications are in `frontend/src/utils/modules.ts`. “Completed” is the module registry status and does not imply every target feature or live-database acceptance scenario is complete.

## Consolidated Navigation

The dashboard presents five expandable groups and eleven workflow tabs. M02 is intentionally shared between **Catalog & Suppliers** and **Procurement & Planning**.

| Group | Workflow tabs |
| :--- | :--- |
| Retail Foundation | Catalog & Suppliers (M01, M02); Sales & Orders (M03, M04, M05) |
| Business Intelligence | Business Insights (M06, M13); Seasonality & Lifecycle (M07, M08) |
| Inventory & Procurement | Inventory & Movements (M09, M10); Procurement & Planning (M02, M11) |
| AI & Predictive Intelligence | Forecasting & Planning (M12, M14); Anomaly Detection (M15) |
| Business Operations | Returns (M16); Finance (M17); Shipping & Delivery (M18) |

Contextual navigation supports products, suppliers, customers, sales orders, and purchase orders. Legacy module routes remain supported. See [Current Implementation & Release Status](docs/IMPLEMENTATION_STATUS_2026-12-05.md) for URL behavior and implementation boundaries.

## Testing & Verification

Latest release verification after PR #12:
- Frontend: typecheck passed, **52/52 Vitest tests passed**, production build passed.
- Backend focused regression suite (M02/M03/M04/M05/M12/M14): **53 passed**.
- FastAPI OpenAPI inspection: **83 paths**, including customer and supplier route groups.
- Environment limitation: one setup-wizard test requires MySQL at `localhost:3306`; it failed because MySQL was unavailable. Browser automation could not attach to Chrome, so manual browser verification remains outstanding.

For repeatable local checks:

```powershell
# Backend (from backend\\)
.\\.venv\\Scripts\\python.exe -m pytest tests/test_m02_suppliers.py tests/test_customer_schemas.py tests/test_m03_guest_and_rules.py tests/test_m03_and_workflows.py tests/test_m04_sales.py tests/test_m05_orders.py tests/test_m12_m14_isolated.py -q

# Frontend (from frontend\\)
npm run typecheck
npx vitest run --no-file-parallelism
npm run build
```

## Key Documentation
- **[Developer Integration Guide](docs/DEVELOPER_INTEGRATION_GUIDE.md)** — Onboarding, shared DB architecture, M03 integration guide, and module rules.
- **[Database Schema](docs/DATABASE_SCHEMA.md)** — Canonical MySQL 8 schema & transaction invariants.
- **[API Documentation](docs/API_DOCUMENTATION.md)** — REST endpoint contracts.
- **[Frontend Guide](frontend/README.md)** — React + TypeScript + Vite SPA structure.
