# CODEBASE_GUIDE.md — NEXORA Architecture & Developer Reference

This guide documents the repository structure, frontend design architecture, backend services, database safeguards, and ML infrastructure in `NEXORA` (React 18 + TypeScript + FastAPI + MySQL 8).

---

## 1. Repository Layout

```text
.
├── backend/
│   ├── alembic/                  # Alembic migrations (0001_stage1_foundation -> 0008_demo_users)
│   ├── app/
│   │   ├── api/routes/           # FastAPI REST endpoints under /api/v1
│   │   ├── core/                 # Config, destructive test guard, X-NEXORA-Workspace/Demo-User provenance
│   │   ├── db/                   # SQLAlchemy 2.x engine/session helpers
│   │   ├── models/               # 45-table InnoDB ORM models
│   │   ├── schemas/              # Pydantic v2 request/response schemas
│   │   ├── seeds/                # Idempotent demo_init.py with protected nexora_db guard
│   │   └── services/             # Domain services, audit outbox, ML inference wrappers
│   ├── ml/
│   │   ├── data/                 # Raw UCI Online Retail II CSV & processed PIT JSON cache
│   │   ├── models/               # Pre-trained 7/15/30/90d .joblib demand forecasting models
│   │   └── src/                  # Leakage-free pipeline & read-only PIT price service
│   └── tests/                    # Pytest suites (SQLite & guarded MySQL concurrency/bootstrap)
├── frontend/
│   ├── index.html                # Inter & JetBrains Mono Google Fonts + SPA root
│   ├── tailwind.config.js        # Semantic HSL tokens, font families, enterprise shadow scale
│   ├── vite.config.ts            # Vite 6 dev/build config + Vitest jsdom setup
│   ├── src/
│   │   ├── app/                  # AppProviders, AppRouter, moduleRoutes, DashboardLayout
│   │   ├── components/navigation/# Executive Sidebar & WorkspaceSwitcher
│   │   ├── components/shared/    # Reusable UI primitives (Button, Card, Table, Modal, Input, etc.)
│   │   ├── contexts/             # ThemeContext (light/dark) & WorkspaceContext
│   │   ├── features/             # M01–M18 feature modules & SetupWizard
│   │   ├── pages/                # WorkspaceSelectionPage (/), DashboardPage (/dashboard), ConsolidatedTabPage
│   │   ├── services/             # Typed fetch client (X-NEXORA-Demo-User / X-NEXORA-Workspace) & API modules
│   │   ├── styles/globals.css    # --nx-* tokens, HSL channel vars, motion keyframes, reduced-motion rules
│   │   ├── system/               # UserManagementPage, SYS-02 Audit, SYS-03 Alerts, SYS-04 Reports
│   │   ├── utils/                # modules.ts (registry & workspace visibility), contextualNavigation.ts
│   │   └── workspaces/           # WorkspaceDashboard overview cards & quick-access module grid
│   └── tests/                    # Vitest + React Testing Library suites (26 files, 96 tests)
├── docs/                         # Authoritative architecture, schema, API, roadmap & issue docs
├── start.ps1                     # Windows launcher (MySQL80 + Alembic + FastAPI + Vite)
└── README.md
```

---

## 2. Frontend Architecture (React 18 + TypeScript + Vite 6)

### Design Foundation & Tokens
- **Typography:** `Inter` UI sans and `JetBrains Mono` loaded in `frontend/index.html`, paired with `tabular-nums` on KPI metrics and financial/stock tables.
- **Color & Surface Tokens:** `frontend/src/styles/globals.css` defines `--nx-*` surface tokens and semantic HSL channel variables (`--background`, `--foreground`, `--primary`, `--muted`, `--muted-foreground`, `--border`, `--destructive`, `--card`) consumed by `frontend/tailwind.config.js` across both light and `.dark` themes.
- **Motion & Accessibility:** Lightweight CSS transitions (`nx-fade-in`, `nx-modal-in`, `nx-backdrop-in`, `nx-dropdown-in`) in `globals.css` with `@media (prefers-reduced-motion: reduce)` support. `Modal.tsx` manages focus trapping, `Escape` / backdrop dismissal, and focus restoration; `Input.tsx` and `Select.tsx` wire `aria-invalid` and `aria-describedby`.

### Application Shell & Routing
- **Strict Two-Page SPA + Setup:** `/` (`WorkspaceSelectionPage`), `/dashboard` + `/dashboard/tab/:tabId` + `/dashboard/:moduleId` (`DashboardPage`), and `/setup` (`SetupWizardPage`).
- **Executive Shell:** `DashboardLayout.tsx` provides a sticky translucent top bar (Notifications, Theme toggle, `BackendStatusBadge`, `WorkspaceSwitcher`, Context menu, Global Search modal), `Sidebar.tsx` provides a collapsible dark navigation rail grouped across 5 operational domains + System links, and `ConsolidatedTabPage.tsx` renders multi-module `role="tablist"` pills and `EntityContextBanner`.
- **Workspaces:** `Store Manager (Admin)`, `Inventory Staff`, `Purchase Manager`, and `Finance Staff` configure UI focus and `X-NEXORA-Workspace` / `X-NEXORA-Demo-User` provenance headers via `WorkspaceContext.tsx` and `services/api/client.ts` (not password login or JWT RBAC).

---

## 3. Backend, Database Safeguards & ML Infrastructure

- **FastAPI Entry (`backend/app/main.py`):** Loads 4 production `.joblib` models (`7d`, `15d`, `30d`, `90d`), historical UCI demand CSV, experimental Task 12 artifacts, PIT price cache, and the SYS-02 Tier 2 `audit_outbox` worker during lifespan startup.
- **P0 Protected Database Safeguards:**
  - `backend/app/seeds/demo_init.py` (`verify_target_database()`) refuses writes to protected `nexora_db` by default unless `NEXORA_ALLOW_PROTECTED_DEMO_INIT=1` or `--allow-protected-db` is explicitly supplied.
  - `backend/app/core/config.py` (`require_destructive_mysql_test_url()`) and `backend/tests/test_m18_shipping.py` require `NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS=1` and a verified non-`nexora_db` test database (`nexora_test_db`) before running destructive MySQL concurrency/migration tests.
- **P1/P1.1 PIT Cache Integrity (`backend/ml/src/point_in_time_price.py`):**
  - `load_index()` is read-only and safe by default during startup—never silently overwriting canonical `backend/ml/data/processed/pit_sku_price_history.json` on fingerprint staleness; `rebuild_index()` is the explicit maintenance operation.

---

## 4. Verified Safe Verification Commands

```powershell
# Frontend (from frontend/)
npx tsc --noEmit
npx vitest run
npm run build

# Backend safe tests (from backend/; destructive MySQL tests skipped by default)
.\.venv\Scripts\python.exe -m pytest tests/test_fresh_clone_bootstrap.py tests/test_m18_shipping.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_experimental_forecast.py -k "cache or pit" -v
```
