# NEXORA — Complete Frontend Textbook

> **Audience:** Student Developers preparing for the NEXORA Academic Project Evaluation  
> **Scope:** 100% grounded in the actual `frontend/src/` and `frontend/vite.config.ts` source code on `main`.

---

## Table of Contents

1. [Introduction to the NEXORA Frontend](#1-introduction-to-the-nexora-frontend)
2. [Technologies Used & Why](#2-technologies-used--why)
3. [Complete Frontend Folder Structure](#3-complete-frontend-folder-structure)
4. [React Fundamentals Used in NEXORA](#4-react-fundamentals-used-in-nexora)
5. [TypeScript Fundamentals Used in NEXORA](#5-typescript-fundamentals-used-in-nexora)
6. [Application Startup & Routing (`main.tsx`, `AppProviders.tsx`, `AppRouter.tsx`)](#6-application-startup--routing)
7. [Workspace & Demo User Selection Workflow](#7-workspace--demo-user-selection-workflow)
8. [`WorkspaceContext` & `ThemeContext`](#8-workspacecontext--themecontext)
9. [API Client & Frontend–Backend Communication](#9-api-client--frontend-backend-communication)
10. [Dashboard Architecture & Navigation](#10-dashboard-architecture--navigation)
11. [All 18 Core Frontend Modules (`M01`–`M18`)](#11-all-18-core-frontend-modules-m01m18)
12. [Shared Components, Charts, Tables & Forms](#12-shared-components-charts-tables--forms)
13. [`SYS-01` to `SYS-04` Frontend Functionality](#13-sys-01-to-sys-04-frontend-functionality)
14. [`SetupWizard` & Application Initialization](#14-setupwizard--application-initialization)
15. [Complete Frontend Execution Flow](#15-complete-frontend-execution-flow)
16. [How the Frontend Communicates with ML via Backend APIs](#16-how-the-frontend-communicates-with-ml-via-backend-apis)
17. [Important Source Files Explained in Detail](#17-important-source-files-explained-in-detail)
18. [Common Frontend Errors & How NEXORA Handles Them](#18-common-frontend-errors--how-nexora-handles-them)
19. [Likely Judge Questions & Answers](#19-likely-judge-questions--answers)
20. [Final Frontend Presentation Script](#20-final-frontend-presentation-script)
21. [Glossary & Final Revision Notes](#21-glossary--final-revision-notes)

---

## 1. Introduction to the NEXORA Frontend

### Simple English
The NEXORA frontend is a **Single-Page Application (SPA)** built with **React 18**, **TypeScript**, and **Vite**. Instead of loading a brand-new HTML page from the server on every click, the browser loads `index.html` once and React dynamically swaps views in memory.

### Why NEXORA Needs It
NEXORA combines 18 retail modules (`M01`–`M18`) and 4 system capabilities (`SYS-01`–`SYS-04`) across 4 operational workspaces (`Store Manager (Admin)`, `Inventory Staff`, `Purchase Manager`, `Finance Staff`). A typed React SPA gives each role a clean, unified dashboard while keeping strict separation between UI context and backend database state.

```mermaid
flowchart LR
  User["Browser User"] --> Page1["Page 1: / (WorkspaceSelectionPage)"]
  Page1 -->|Selects Demo User| Ctx["WorkspaceContext + localStorage"]
  Ctx --> Page2["Page 2: /dashboard (DashboardPage)"]
  Page2 --> Modules["M01-M18 & SYS-01..SYS-04"]
  Modules --> Client["apiClient (client.ts)"]
  Client -->|REST + X-NEXORA-Demo-User + X-NEXORA-Workspace| Backend["FastAPI Backend (:8000)"]
```

---

## 2. Technologies Used & Why

From `frontend/package.json`:
- **React (`^18.3.1`) & React DOM (`^18.3.1`):** Component-based UI rendering.
- **TypeScript (`^5.8.3`):** Static type safety so API payloads (`Product`, `Order`, `DemoUser`, `WorkspaceId`) match backend Pydantic schemas at compile time.
- **Vite (`^6.x` via `vite` + `@vitejs/plugin-react`):** Fast local dev server (`localhost:5173`), instant Hot Module Replacement (HMR), production bundling, and `/api` proxy support for ngrok demos.
- **React Router DOM (`^6.30.1`):** Client-side routing (`/`, `/dashboard`, `/dashboard/:moduleId`, `/dashboard/tab/:tabId`, `/setup`).
- **Tailwind CSS (`^3.4.17`):** Utility-first styling with dark mode (`dark:` classes toggled on `<html>`).
- **Lucide React (`^0.554.0`):** Crisp vector icons for cards, navigation, and status badges.
- **Vitest (`^3.2.4`), Testing Library (`@testing-library/react`), `jsdom`:** Automated frontend unit and integration tests (`26` test files, `92` tests).

---

## 3. Complete Frontend Folder Structure

```text
frontend/
├── vite.config.ts                # Port 5173, @ alias, ngrok allowedHosts & /api proxy
├── package.json                  # Scripts: dev, typecheck, build, test
├── src/
│   ├── main.tsx                  # React root mount -> AppProviders -> AppRouter
│   ├── app/
│   │   ├── providers/AppProviders.tsx   # ThemeProvider > WorkspaceProvider > BrowserRouter
│   │   ├── router/AppRouter.tsx         # Setup gate + /, /dashboard, /setup routes
│   │   ├── router/moduleRoutes.tsx      # Maps M01..M18 IDs to page components
│   │   └── layouts/DashboardLayout.tsx  # Sticky header, Sidebar, alerts bell, search, switcher
│   ├── contexts/
│   │   ├── WorkspaceContext.tsx         # activeWorkspace, activeDemoUserKey, localStorage
│   │   └── ThemeContext.tsx             # light/dark mode toggle
│   ├── pages/
│   │   ├── WorkspaceSelection/WorkspaceSelectionPage.tsx  # Page 1 (/)
│   │   └── Dashboard/DashboardPage.tsx                    # Page 2 (/dashboard)
│   ├── features/
│   │   ├── M01-ProductManagement/ ... M18-ShippingDelivery/
│   │   └── SetupWizard/                 # First-run MySQL setup UI
│   ├── system/                          # UserManagementPage, AuditHistoryPage, NotificationsPage, ReportsExportsPage
│   ├── components/
│   │   ├── navigation/                  # Sidebar.tsx, WorkspaceSwitcher.tsx
│   │   └── shared/                      # Button, Card, Table, Modal, Input, Select, StatusBadge, etc.
│   ├── services/api/
│   │   ├── client.ts                    # apiRequest(), ApiError, same-origin proxy logic
│   │   └── demoUsers.ts                 # /api/v1/demo-users CRUD client
│   ├── types/                           # workspace.ts, api.ts, sys03.ts, sys04.ts, m13.ts, m15.ts
│   └── utils/                           # modules.ts (18 modules + 4 workspaces), contextualNavigation.ts
└── tests/                               # 26 Vitest suites
```

---

## 4. React Fundamentals Used in NEXORA

1. **Functional Components & JSX:** Every page and widget (`WorkspaceSelectionPage`, `DashboardPage`, `M01Page`) is a TypeScript function returning JSX.
2. **`useState`:** Stores local UI state — e.g. `demoUsers` list in `WorkspaceSelectionPage.tsx`, `searchOpen` modal toggle in `DashboardLayout.tsx`, form fields, and loading/error flags.
3. **`useEffect`:** Runs side effects after render — e.g. `AppRouter.tsx` calls `setupApi.getStatus()` on mount; `WorkspaceSelectionPage.tsx` fetches `demoUsersApi.list(true)` with an `active` cleanup flag to avoid setting state after unmount.
4. **`useCallback`:** Memoizes `refreshHeaderAlerts` in `DashboardLayout.tsx` so the `nexora-alerts-updated` event listener stays stable.
5. **Context API (`createContext` / `useContext`):** Shares `activeWorkspace` (`WorkspaceContext.tsx`) and `theme` (`ThemeContext.tsx`) across the whole component tree without prop-drilling.

---

## 5. TypeScript Fundamentals Used in NEXORA

- **Union Literal Types (`src/types/workspace.ts`):**
  - `WorkspaceId = 'store_manager' | 'inventory_staff' | 'purchase_manager' | 'finance_staff'`
  - `CoreModuleId = 'M01' | 'M02' | ... | 'M18'`
  If a developer mistypes `'store_manger'`, TypeScript fails at `npm run typecheck` before runtime.
- **Interfaces for API Contracts:** Every module defines `types/index.ts` (e.g., `DemoUser`, `AlertItem`, `ForecastApiResponse`) matching FastAPI's Pydantic v2 schemas.
- **Generic Helper (`apiRequest<T>` in `src/services/api/client.ts`):** Callers specify the expected response type (`apiClient.get<DemoUserListResponse>(...)`), giving full autocomplete on `res.items`.

---

## 6. Application Startup & Routing

### Entry Point (`frontend/src/main.tsx`)
```tsx
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppProviders>
      <AppRouter />
    </AppProviders>
  </React.StrictMode>
)
```
1. `AppProviders.tsx` wraps the app in `ThemeProvider` → `WorkspaceProvider` → `BrowserRouter`.
2. `AppRouter.tsx` checks `setupApi.getStatus()` on mount:
   - If `res.needs_setup === true`, all routes render `SetupWizardPage`.
   - Otherwise, routes map:
     - `/` → `WorkspaceSelectionPage`
     - `/dashboard`, `/dashboard/tab/:tabId`, `/dashboard/:moduleId` → `DashboardPage`
     - `/setup` → `SetupWizardPage`
     - `*` → `<Navigate to="/" replace />`

*If `AppRouter.tsx` is removed:* Nothing maps URLs to React components, and the first-run setup gate stops working.

---

## 7. Workspace & Demo User Selection Workflow

### File: `frontend/src/pages/WorkspaceSelection/WorkspaceSelectionPage.tsx`
- Renders exact heading: **`Welcome to NEXORA — Select Your Workspace`**.
- On mount, calls `demoUsersApi.list(true)` (`GET /api/v1/demo-users?active_only=true`) to load persisted active demo users from MySQL.
- If `hasSavedWorkspace` is true (and `?select=1` is not in the URL), redirects immediately to `/dashboard`.
- When the user clicks a card:
  ```tsx
  const handleSelectWorkspace = (workspaceId: WorkspaceId, demoUserKey?: string) => {
    setWorkspace(workspaceId, demoUserKey)
    navigate('/dashboard')
  }
  ```
- **Error resilience:** If `/api/v1/demo-users` fails, `demoUsersError` displays a banner and falls back to `WORKSPACES` cards (which use default demo user keys in `WorkspaceContext`), without ever granting unauthenticated backend access.

---

## 8. `WorkspaceContext` & `ThemeContext`

### `WorkspaceContext` (`frontend/src/contexts/WorkspaceContext.tsx`)
- Persists two keys in `window.localStorage`:
  - `nexora.workspace` (`WORKSPACE_STORAGE_KEY`)
  - `nexora.demo_user` (`DEMO_USER_STORAGE_KEY`)
- Exposes `{ activeWorkspace, activeDemoUserKey, hasSavedWorkspace, setWorkspace }`.
- `setWorkspace(workspace, demoUserKey)` resolves `demoUserKey ?? DEFAULT_DEMO_USER_BY_WORKSPACE[workspace]` and updates both React state and `localStorage`.
- **Crucial Academic Note:** Workspace selection is **UI operational context + demonstration-level authorization**, NOT password login, JWTs, or sessions.

### `ThemeContext` (`frontend/src/contexts/ThemeContext.tsx`)
- Manages `'light' | 'dark'`, persists `nexora.theme` in `localStorage`, and toggles the `dark` class on `document.documentElement`.

---

## 9. API Client & Frontend–Backend Communication

### File: `frontend/src/services/api/client.ts`
Every frontend API call goes through `apiRequest<T>(path, options)`:
1. **URL Resolution (`buildUrl`):**
   - Locally (`localhost:5173`), uses `API_BASE_URL` (`http://localhost:8000`).
   - When accessed via an external host (such as `https://*.ngrok-free.dev`) with `VITE_API_BASE_URL` unset, `useSameOriginProxy` is `true`, so `buildUrl` returns a relative path (`/api/v1/...`), which `vite.config.ts` proxies to `http://localhost:8000` — avoiding CORS and localhost errors for external reviewers!
2. **Automatic Demo-User Header:**
   - Reads `window.localStorage.getItem('nexora.demo_user')` and automatically attaches `X-NEXORA-Demo-User: <user_key>`.
   - Feature services (like `forecastApi.ts`, `plannerApi.ts`) attach `X-NEXORA-Workspace: <workspace>`.
3. **Structured Errors (`ApiError`):**
   - If `!response.ok` (e.g., `403`, `404`, `409`, `422`, `503`), extracts `payload.detail` and throws `new ApiError(response.status, message, detail)`.

---

## 10. Dashboard Architecture & Navigation

- **`DashboardLayout.tsx`:** Provides the top header (`NEXORA`, current workspace badge, global Search modal, `SYS-03` Alerts Bell with live `activeAlertCount`, `WorkspaceSwitcher`, Theme toggle, User Management shortcut for `store_manager`), plus the collapsible `Sidebar`.
- **`DashboardPage.tsx`:** Reads `:moduleId` and `:tabId` from `useParams()`.
  - No params → `WorkspaceDashboard` (KPIs + quick-access cards).
  - `moduleId === 'user-management'` → `UserManagementPage` (guarded to `store_manager` only).
  - `SYS-02` / `SYS-03` / `SYS-04` → `AuditHistoryPage` / `NotificationsPage` / `ReportsExportsPage`.
  - `M01`–`M18` → checks `getVisibleCoreModules(activeWorkspace)` and renders `MODULE_PAGES[moduleId]`. Unauthorized modules redirect to `/dashboard`.
- **`utils/modules.ts`:** Single source of truth for which modules each workspace can see (e.g., `M14` is hidden from `finance_staff`; `M03`/`M04` are visible to `store_manager` and `finance_staff`).

---

## 11. All 18 Core Frontend Modules (`M01`–`M18`)

Each module under `frontend/src/features/MXX-*/` follows a clean pattern: `*Page.tsx` (or `views/` + `hooks/`), `services/*Api.ts`, `types/index.ts`, and `components/`:
- **Group 1 — Retail Foundation:** `M01` Product Management (`CategorySection`, `ProductFormModal`, `UomConversionsModal`), `M02` Supplier Management (`SupplierProductsPanel`), `M03` Customer Management (`CustomerDetailDrawer`, `CustomerFormModal`), `M04` Sales Management, `M05` Order Management.
- **Group 2 — Business Intelligence:** `M06` Business Intelligence (`BiCharts`, `KpiSummaryGrid`, `SkuRankingsTable`, `useAnalytics`), `M07` Seasonal Demand Calendar, `M08` Product Lifecycle Intelligence (`DiscontinueConfirmModal`, `LifecycleSettingsPanel`, `useLifecycle`).
- **Group 3 — Inventory & Procurement:** `M09` Inventory Control (`InventoryDetailPanel` showing 5 metrics: Physical, Reserved, Available, Incoming, Projected), `M10` Stock Movement Tracking, `M11` Purchase Planning Simulator (`SimulatorPanel`, `PurchaseOrderFormModal`, `PurchaseOrderDetailModal`, `ProcurementSettingsPanel`).
- **Group 4 — AI & Predictive Intelligence:** `M12` Demand Forecasting (`ForecastHorizonChart`, `ModelMetricsPanel`, `useDemandForecast`), `M13` Price & Revenue Intelligence, `M14` Predictive Planner (`PlannerKpiCards`, `SkuEvaluationModal`, `InventoryRecommendPanel`, `usePredictivePlanner`), `M15` Anomaly Detection.
- **Group 5 — Operations:** `M16` Return Intelligence, `M17` Billing & Finance (`INR` invoices, payments, credit notes, refunds), `M18` Shipping & Delivery (`CreateShipmentModal`, `ShipmentDetailDrawer`).

---

## 12. Shared Components, Charts, Tables & Forms

Located in `frontend/src/components/shared/`:
- **Layout & Feedback:** `Card`, `PageHeader`, `LoadingSpinner`, `Skeleton`, `EmptyState`, `ErrorState`, `StatusBadge`, `BackendStatusBadge`.
- **Interactive Controls:** `Button`, `Input`, `Select`, `Modal`, `ConfirmDialog`, `Table`.
- **Cross-Module Navigation:** `EntityContextBanner` and `RelatedModulesMenu` (`utils/contextualNavigation.ts`).
- **Module Visualizations:** Custom SVG/CSS charts in `M06` (`BiCharts.tsx`), `M12` (`ForecastHorizonChart.tsx`), `M13` (`M13Page.tsx`).

---

## 13. `SYS-01` to `SYS-04` Frontend Functionality

- **`SYS-01` Workspace & User Selection:** `WorkspaceSelectionPage.tsx`, `WorkspaceSwitcher.tsx`, and `system/UserManagementPage.tsx` (create/activate/deactivate/delete demo users; backend blocks modifying the last active Store Manager).
- **`SYS-02` Centralized Audit History:** `system/AuditHistoryPage.tsx` + `services/api/audit.ts` (Store Manager-only cross-module audit log viewer + outbox status).
- **`SYS-03` Smart Alerts:** `system/NotificationsPage.tsx` + `services/alertsApi.ts` + header bell in `DashboardLayout.tsx` (acknowledges/resolves alerts and dispatches `nexora-alerts-updated`).
- **`SYS-04` Reports & Export:** `system/ReportsExportsPage.tsx` + `services/reportsApi.ts` (paginated previews + CSV/JSON exports).

---

## 14. `SetupWizard` & Application Initialization

- `frontend/src/features/SetupWizard/SetupWizardPage.tsx` + `setupApi.ts`.
- On startup, `AppRouter.tsx` calls `GET /api/v1/setup/status`. If `needs_setup === true`, the user is guided through MySQL connection testing, database creation, Alembic migration, and verification.
- On the backend, `/api/v1/setup/*` endpoints are restricted to localhost (`403` when called via ngrok), protecting database setup during public demos.

---

## 15. Complete Frontend Execution Flow

```mermaid
sequenceDiagram
  participant B as Browser
  participant R as AppRouter
  participant WS as WorkspaceSelectionPage
  participant C as WorkspaceContext
  participant API as client.ts (apiRequest)
  participant BE as FastAPI (/api/v1)

  B->>R: Load /
  R->>API: GET /api/v1/setup/status
  API-->>R: needs_setup: false
  R->>WS: Render WorkspaceSelectionPage
  WS->>API: GET /api/v1/demo-users?active_only=true
  API-->>WS: 4 active demo users
  B->>WS: Click "Store Manager (Admin)"
  WS->>C: setWorkspace('store_manager', 'demo_store_manager')
  C->>C: Save to localStorage
  WS->>B: navigate('/dashboard')
  B->>BE: GET /api/v1/products (+ X-NEXORA-Demo-User & X-NEXORA-Workspace)
  BE-->>B: 200 OK JSON
```

---

## 16. How the Frontend Communicates with ML via Backend APIs

The browser **never** runs Python or `.joblib` models directly. Instead:
- **`M12` (`forecastApi.ts` + `useDemandForecast.ts`):** Calls `/api/v1/forecast/horizons`, `/api/v1/forecast/model-metrics`, `/api/v1/forecast/model-info`, `/api/v1/forecast/sku/{stock_code}`, `/api/v1/forecast/predict`, `/api/v1/forecast/b2b/aggregate`, `/api/v1/forecast/retrain` to display `7/15/30/90`-day predictions and WAPE/MAE/RMSE metrics.
- **`M14` (`plannerApi.ts` + `usePredictivePlanner.ts`):** Calls `GET /api/v1/planner/recommendations`, `POST /api/v1/planner/evaluate-sku`, `POST /api/v1/planner/refresh`, and `POST /api/v1/inventory/recommend` to show replenishment risk (`CRITICAL`, `ELEVATED`, `SAFE`, `UNAVAILABLE`) and trigger `SYS-03` alerts.

---

## 17. Important Source Files Explained in Detail

1. `frontend/src/services/api/client.ts`: Central `fetch` wrapper, `buildUrl` (localhost vs ngrok proxy), `X-NEXORA-Demo-User` injection, and `ApiError` normalization.
2. `frontend/src/contexts/WorkspaceContext.tsx`: Persists `nexora.workspace` and `nexora.demo_user` in `localStorage`.
3. `frontend/src/app/router/AppRouter.tsx`: Setup-status gate + two-page routing (`/` and `/dashboard`).
4. `frontend/src/pages/Dashboard/DashboardPage.tsx`: Enforces module visibility per workspace and renders `WorkspaceDashboard`, `SYS-02..04`, `UserManagementPage`, or `M01`–`M18`.
5. `frontend/src/utils/modules.ts`: Defines the 4 workspaces, 18 core modules, 4 supporting capabilities, and role visibility rules.

---

## 18. Common Frontend Errors & How NEXORA Handles Them

- **HTTP `403` (Forbidden):** Missing/inactive/mismatched `X-NEXORA-Demo-User` or restricted workspace (e.g., `finance_staff` accessing `M14` or `SYS-02`). `apiRequest` throws `ApiError(403, detail)` and views render `ErrorState`.
- **HTTP `409` (Conflict):** Duplicate SKU/category or concurrent `M14` portfolio refresh (`formatPlannerApiError` shows `"A portfolio refresh is already running..."`).
- **HTTP `422` (Validation Error):** Invalid query/form fields; Pydantic returns field details.
- **HTTP `503` (Service Unavailable):** Backend DB/ML not ready; `BackendStatusBadge` shows degraded/offline state.

---

## 19. Likely Judge Questions & Answers

*(See `docs/learning/FRONTEND_VIVA_CHEATSHEET.md` for the complete 40+ Q&A bank.)*

---

## 20. Final Frontend Presentation Script

> "Our NEXORA frontend is a React 18 and TypeScript Single-Page Application built with Vite and Tailwind CSS. It follows a strict two-page architecture: `/` is the Workspace Selection page, and `/dashboard` is the unified operational dashboard. When a user selects a demo user—such as Store Manager, Inventory Staff, Purchase Manager, or Finance Staff—`WorkspaceContext` stores the workspace and demo-user key in `localStorage`. Every API call goes through our central `apiClient` in `client.ts`, which automatically attaches `X-NEXORA-Demo-User` and `X-NEXORA-Workspace` headers and normalizes FastAPI errors via `ApiError`. Inside `/dashboard`, `DashboardPage` and `modules.ts` dynamically filter navigation across all 18 core modules (`M01`–`M18`) and 4 system capabilities (`SYS-01`–`SYS-04`), including ML demand forecasting (`M12`) and predictive replenishment (`M14`). Finally, `vite.config.ts` and `client.ts` support same-origin proxying so the entire app works seamlessly over a single public ngrok URL without CORS issues."

---

## 21. Glossary & Final Revision Notes

- **SPA (Single-Page Application):** Web app that loads one HTML shell and updates views via React Router.
- **Context API:** React mechanism for sharing global state (`WorkspaceContext`, `ThemeContext`) without prop drilling.
- **Provenance Headers:** `X-NEXORA-Demo-User` + `X-NEXORA-Workspace` sent on every protected request.
- **Same-Origin Proxy:** Vite forwarding `/api`, `/health`, `/ready` to `http://localhost:8000` when accessed via ngrok.
- **Revision Checklist:** Know `main.tsx` → `AppProviders` → `AppRouter` → `WorkspaceSelectionPage` → `DashboardPage` → `client.ts` → `modules.ts` cold!
