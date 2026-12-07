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
    - [11A. Complete Feature & Code-Location Reference](#11a-complete-feature--code-location-reference)
12. [Shared Components, Charts, Tables & Forms](#12-shared-components-charts-tables--forms)
13. [`SYS-01` to `SYS-04` Frontend Functionality](#13-sys-01-to-sys-04-frontend-functionality)
14. [`SetupWizard` & Application Initialization](#14-setupwizard--application-initialization)
15. [Complete Frontend Execution Flow](#15-complete-frontend-execution-flow)
    - [15A. Nine End-to-End Feature Execution Flows](#15a-nine-end-to-end-feature-execution-flows)
16. [How the Frontend Communicates with ML via Backend APIs](#16-how-the-frontend-communicates-with-ml-via-backend-apis)
17. [Important Source Files Explained in Detail](#17-important-source-files-explained-in-detail)
    - [17A. 20 Verified Code Snippet Examinations & 5 Hypothetical Change Questions](#17a-20-verified-code-snippet-examinations--5-hypothetical-change-questions)
18. [Common Frontend Errors & How NEXORA Handles Them](#18-common-frontend-errors--how-nexora-handles-them)
19. [Likely Judge Questions & Answers (60 Live-Code Viva Q&As)](#19-likely-judge-questions--answers)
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

### 11A. Complete Feature & Code-Location Reference

| Feature / Area | Exact Source File(s) | Key Component / Function (Verified Line) | Connected Files & Backend API Endpoints |
| :--- | :--- | :--- | :--- |
| **App Startup** | `frontend/src/main.tsx` | `ReactDOM.createRoot(...)` (`L7`) | Mounts `AppProviders` (`AppProviders.tsx:L10`) & `AppRouter` (`AppRouter.tsx:L9`) |
| **Routing & Setup Gate** | `frontend/src/app/router/AppRouter.tsx` | `AppRouter()` (`L9`) | Calls `setupApi.getStatus()` (`setupApi.ts:L61` → `GET /api/v1/setup/status`); routes `/`, `/dashboard`, `/setup` |
| **Module Map** | `frontend/src/app/router/moduleRoutes.tsx` | `MODULE_PAGES` (`L22-L41`) | Maps `M01`–`M18` to feature page components |
| **Workspace Selection** | `frontend/src/pages/WorkspaceSelection/WorkspaceSelectionPage.tsx` | `WorkspaceSelectionPage()` (`L31`) | Calls `demoUsersApi.list(true)` (`GET /api/v1/demo-users?active_only=true`); updates `WorkspaceContext` |
| **Unified Dashboard** | `frontend/src/pages/Dashboard/DashboardPage.tsx` | `DashboardPage()` (`L18`) | Wraps content in `DashboardLayout` (`DashboardLayout.tsx:L24`); enforces `getVisibleCoreModules` (`modules.ts`) |
| **Navigation & Switcher** | `frontend/src/components/navigation/Sidebar.tsx`, `WorkspaceSwitcher.tsx` | `Sidebar()` (`L50`), `WorkspaceSwitcher()` (`L10`) | Reads `useWorkspace()`, updates workspace & redirects if active module is hidden |
| **Contexts** | `frontend/src/contexts/WorkspaceContext.tsx`, `ThemeContext.tsx` | `WorkspaceProvider` (`L59`), `ThemeProvider` (`L29`) | Persists `nexora.workspace`, `nexora.demo_user`, `nexora.theme` in `localStorage` |
| **API Client** | `frontend/src/services/api/client.ts` | `apiRequest<T>()` (`L38`), `buildUrl()` (`L23`), `ApiError` (`L7`) | Attaches `X-NEXORA-Demo-User`; switches to relative URLs on non-localhost hosts (ngrok proxy) |
| **M01 Products** | `features/M01-ProductManagement/M01Page.tsx`, `services/m01Api.ts` | `M01Page()` (`L31`), `loadProducts()` (`L89`) | `/api/v1/products`, `/api/v1/categories`, `/api/v1/products/{id}/uom-conversions` |
| **M02 Suppliers** | `features/M02-SupplierManagement/M02Page.tsx`, `services/m02Api.ts` | `M02Page()` (`L8`), `SupplierProductsPanel` | `/api/v1/suppliers`, `/api/v1/suppliers/{id}/products`, `/api/v1/suppliers/lead-time/{product_id}` |
| **M03 Customers** | `features/M03-CustomerManagement/M03Page.tsx`, `services/m03Api.ts` | `M03Page()` (`L8`), `CustomerFormModal` | `/api/v1/customers`, `/api/v1/customers/{id}` (`store_manager` & `finance_staff`) |
| **M04 Sales** | `features/M04-SalesManagement/M04Page.tsx`, `services/m04Api.ts` | `M04Page()` (`L6`) | `/api/v1/sales`, `/api/v1/sales/summary`, `/api/v1/sales/{id}/reverse` |
| **M05 Orders** | `features/M05-OrderManagement/M05Page.tsx`, `services/m05Api.ts` | `M05Page()` (`L7`) | `/api/v1/orders`, `/api/v1/orders/{id}/confirm`, `/fulfill`, `/cancel` |
| **M06 BI Analytics** | `features/M06-BusinessIntelligence/views/BusinessIntelligenceView.tsx`, `hooks/useAnalytics.ts` | `BusinessIntelligenceView()` (`L39`) | `/api/v1/analytics/{summary,timeseries,countries,sku-rankings,comparisons}` |
| **M07 Seasonal** | `features/M07-SeasonalDemand/M07Page.tsx`, `services/m07Api.ts` | `M07Page()` (`L53`) | `/api/v1/intelligence/seasonality/{day-of-week,heatmap,monthly-surges,compare}` |
| **M08 Lifecycle** | `features/M08-ProductLifecycle/views/ProductLifecycleView.tsx`, `hooks/useLifecycle.ts` | `ProductLifecycleView()` (`L81`) | `/api/v1/intelligence/lifecycle`, `/discontinue`, `/api/v1/settings/lifecycle` |
| **M09 Inventory** | `features/M09-InventoryControl/M09Page.tsx`, `services/m09Api.ts` | `M09Page()` (`L45`), `InventoryDetailPanel` | `/api/v1/inventory`, `/api/v1/inventory/adjustments`, `/api/v1/settings/inventory` |
| **M10 Movements** | `features/M10-StockMovement/M10Page.tsx`, `services/m10Api.ts` | `M10Page()` (`L52`) | `/api/v1/inventory/movements`, `/api/v1/inventory/{product_id}/movements` |
| **M11 Procurement** | `features/M11-PurchasePlanning/M11Page.tsx`, `services/m11Api.ts` | `M11Page()` (`L52`), `SimulatorPanel` | `/api/v1/simulator/calculate`, `/api/v1/purchase-orders`, `/api/v1/settings/procurement` |
| **M12 Forecasting** | `features/M12-DemandForecasting/M12Page.tsx`, `views/DemandForecastingView.tsx`, `hooks/useDemandForecast.ts` | `M12Page()` (`L3`), `DemandForecastingView()` (`L68`) | `/api/v1/forecast/{horizons,model-metrics,model-info,predict,sku/{sku},b2b/aggregate,retrain}` |
| **M13 Price/Rev** | `features/M13-PriceRevenue/M13Page.tsx`, `services/m13Api.ts` | `M13Page()` (`L44`) | `/api/v1/intelligence/price-distribution`, `/price-correlation`, `/revenue-contribution` |
| **M14 Planner** | `features/M14-PredictivePlanner/M14Page.tsx`, `views/PredictivePlannerView.tsx`, `hooks/usePredictivePlanner.ts` | `M14Page()` (`L3`), `PredictivePlannerView()` (`L38`) | `/api/v1/planner/{recommendations,evaluate-sku,refresh}`, `/api/v1/inventory/recommend` |
| **M15 Anomalies** | `features/M15-AnomalyDetection/M15Page.tsx`, `services/m15Api.ts` | `M15Page()` (`L56`) | `/api/v1/intelligence/anomalies`, `/scan`, `/api/v1/settings/anomalies` |
| **M16 Returns** | `features/M16-ReturnIntelligence/M16Page.tsx`, `services/m16Api.ts` | `M16Page()` (`L54`) | `/api/v1/returns`, `/api/v1/intelligence/returns/summary` |
| **M17 Finance** | `features/M17-BillingFinance/M17Page.tsx`, `services/m17Api.ts` | `M17Page()` (`L74`) | `/api/v1/invoices`, `/payments`, `/credit-notes`, `/refunds`, `/api/v1/finance/reconciliation` |
| **M18 Shipping** | `features/M18-ShippingDelivery/M18Page.tsx`, `services/m18Api.ts` | `M18Page()` (`L33`) | `/api/v1/shipping`, `/orders`, `/pick-lists`, `/{id}/packing-slip`, `/{id}/label`, `/{id}/status` |
| **SYS-01 Users** | `system/UserManagementPage.tsx`, `services/api/demoUsers.ts` | `UserManagementPage()` (`L29`), `loadUsers()` (`L45`) | `/api/v1/demo-users` (`GET`, `POST`, `PATCH`, `DELETE`) (`store_manager` only) |
| **SYS-02 Audit** | `system/AuditHistoryPage.tsx`, `services/api/audit.ts` | `AuditHistoryPage()` (`L57`), `loadLogs()` (`L86`) | `/api/v1/history`, `/api/v1/history/outbox` (`store_manager` only) |
| **SYS-03 Alerts** | `system/NotificationsPage.tsx`, `services/alertsApi.ts` | `NotificationsPage()` (`L42`) | `/api/v1/alerts`, `/api/v1/alerts/{id}/acknowledge`, `/resolve` |
| **SYS-04 Reports** | `system/ReportsExportsPage.tsx`, `services/reportsApi.ts` | `ReportsExportsPage()` (`L29`) | `/api/v1/reports`, `/api/v1/reports/export` |
| **SetupWizard** | `features/SetupWizard/SetupWizardPage.tsx`, `setupApi.ts` | `SetupWizardPage()` (`L18`) | `/api/v1/setup/{status,test-connection,create-database,configure,migrate,verify}` (localhost-only) |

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

### 15A. Nine End-to-End Feature Execution Flows

Every flow follows: **User action → React component → Event handler → API service → Backend endpoint → Response → Frontend state update → UI rendering**:

1. **Workspace Selection (`SYS-01`):** Click "Store Manager (Admin)" card → `WorkspaceSelectionPage.tsx` (`L68`) `handleSelectWorkspace('store_manager', 'demo_store_manager')` → `WorkspaceContext.setWorkspace` (`L70`) saves `nexora.workspace` & `nexora.demo_user` to `localStorage` → `navigate('/dashboard')` → `DashboardPage` renders `WorkspaceDashboard` with Store Manager modules.
2. **Product Management (`M01`):** Type search or click "Save" in `ProductFormModal` → `M01Page.tsx` (`L89`) `loadProducts()` → `m01Api.listProducts` → `GET /api/v1/products` (+ `X-NEXORA-Demo-User` & `X-NEXORA-Workspace`) → `PaginatedProductResponse` → `setProducts(res.items)` → `Table` re-renders rows.
3. **Inventory Control (`M09`):** Click product row or submit stock adjustment → `M09Page.tsx` (`L45`) → `m09Api` → `GET /api/v1/inventory` / `POST /api/v1/inventory/adjustments` → backend updates `inventory` + appends `inventory_movements` + writes Tier 1 `audit_logs` → `InventoryDetailPanel` renders 5 metrics (`Physical`, `Reserved`, `Available`, `Incoming`, `Projected`).
4. **Sales & Orders (`M04`/`M05`):** Click "Confirm" or "Fulfill" on an order → `M05Page.tsx` (`L7`) → `m05Api` → `POST /api/v1/orders/{id}/confirm` or `/fulfill` → backend reserves/deducts stock atomically → `M05Page` refreshes order list & status badges; `M04Page` (`L6`) displays realized `transactions`.
5. **Demand Forecasting (`M12`):** Select SKU & click "Generate Forecast" → `DemandForecastingView.tsx` (`L68`) → `useDemandForecast.ts` → `forecastApi.ts` → `POST /api/v1/forecast/` or `GET /api/v1/forecast/sku/{stock_code}` → FastAPI runs `.joblib` models on historical CSV/B2B features → `NormalizedForecastResult` updates `ForecastHorizonChart` & `ModelMetricsPanel`.
6. **Predictive Planner (`M14`):** Change horizon or click "Refresh Portfolio" → `PredictivePlannerView.tsx` (`L38`) → `usePredictivePlanner.ts` (`L48` `loadRecommendations()`, `L92` `refreshAndEmitAlerts()`) → `plannerApi.ts` → `GET /api/v1/planner/recommendations` / `POST /api/v1/planner/refresh` → backend combines M12 forecast + M09 stock + M02 lead time → `setData(res)` renders `CRITICAL`/`ELEVATED`/`SAFE`/`UNAVAILABLE` rows & dispatches `nexora-alerts-updated`.
7. **Anomaly Detection (`M15`):** Click "Run Anomaly Scan" → `M15Page.tsx` (`L56`) → `m15Api.ts` (`L51`) → `POST /api/v1/intelligence/anomalies/scan` → backend detects demand/stock/PO spikes → updates anomaly event table.
8. **Smart Alerts (`SYS-03`):** Click "Acknowledge" or "Resolve" → `NotificationsPage.tsx` (`L42`) → `alertsApi.ts` (`L40`, `L47`) → `PATCH /api/v1/alerts/{id}/acknowledge` → `window.dispatchEvent(new Event('nexora-alerts-updated'))` → `DashboardLayout.tsx` (`L37`) refreshes header bell badge count.
9. **Reports & Export (`SYS-04`):** Select domain & click "Export CSV" → `ReportsExportsPage.tsx` (`L29`) → `reportsApi.ts` (`L35`, `L55`) → `GET /api/v1/reports/export` → backend sanitizes CSV cells (`=`, `+`, `-`, `@`) & writes Tier 1 `REPORT_EXPORTED` audit log → browser downloads file.

*(Note: Full multi-step live MySQL mutation flows for every modal were verified at the API/Vitest level; `SetupWizard` `/api/v1/setup/*` is intentionally blocked with `403` when accessed over external ngrok hosts.)*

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

### 17A. 20 Verified Code Snippet Examinations & 5 Hypothetical Change Questions

#### Snippet 1 — `frontend/src/main.tsx` (`L7-L13`)
```tsx
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppProviders>
      <AppRouter />
    </AppProviders>
  </React.StrictMode>
)
```
- **Judge Question:** Why is `AppProviders` wrapped *outside* `AppRouter`?
- **Answer:** So `ThemeContext`, `WorkspaceContext`, and `BrowserRouter` are available to every route inside `AppRouter` (including `SetupWizardPage`, `WorkspaceSelectionPage`, and `DashboardPage`).
- **Common Mistake:** Saying `main.tsx` renders `App.tsx` (NEXORA uses `AppProviders` + `AppRouter` directly).

#### Snippet 2 — `frontend/src/app/providers/AppProviders.tsx` (`L10-L18`)
```tsx
export function AppProviders({ children }: AppProvidersProps) {
  return (
    <ThemeProvider>
      <WorkspaceProvider>
        <BrowserRouter>{children}</BrowserRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}
```
- **Judge Question:** What breaks if `<WorkspaceProvider>` is removed?
- **Answer:** Any component calling `useWorkspace()` throws `'useWorkspace must be used within a WorkspaceProvider'` (`WorkspaceContext.tsx:L95`).

#### Snippet 3 — `frontend/src/app/router/AppRouter.tsx` (`L12-L27`)
```tsx
  useEffect(() => {
    let active = true
    setupApi.getStatus().then((res) => {
      if (active && res && res.needs_setup === true) setNeedsSetup(true)
    }).catch(() => {})
    return () => { active = false }
  }, [])
```
- **Judge Question:** Why does `.catch(() => {})` ignore errors here?
- **Answer:** If the backend is offline, mocked in Vitest, or accessed via ngrok (where `/api/v1/setup/status` returns `403`), the app still renders `/` and `/dashboard` instead of crashing.

#### Snippet 4 — `frontend/src/app/router/AppRouter.tsx` (`L41-L45`)
```tsx
      <Route path="/" element={<WorkspaceSelectionPage />} />
      <Route path="/dashboard" element={<DashboardPage />} />
      <Route path="/dashboard/tab/:tabId" element={<DashboardPage />} />
      <Route path="/dashboard/:moduleId" element={<DashboardPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
```
- **Judge Question:** How does NEXORA enforce its "two-page architecture" while supporting 18 modules?
- **Answer:** All `/dashboard/*` sub-routes render `DashboardPage`, which swaps the inner module component inside `DashboardLayout` using URL params (`moduleId`, `tabId`).

#### Snippet 5 — `frontend/src/contexts/WorkspaceContext.tsx` (`L70-L81`)
```tsx
  const setWorkspace = (workspace: WorkspaceId, demoUserKey?: string) => {
    const resolvedDemoKey = demoUserKey ?? DEFAULT_DEMO_USER_BY_WORKSPACE[workspace]
    setActiveWorkspace(workspace)
    setActiveDemoUserKey(resolvedDemoKey)
    setHasSavedWorkspace(true)
    try {
      window.localStorage.setItem(WORKSPACE_STORAGE_KEY, workspace)
      window.localStorage.setItem(DEMO_USER_STORAGE_KEY, resolvedDemoKey)
    } catch {}
  }
```
- **Judge Question:** Where do `nexora.workspace` and `nexora.demo_user` get synchronized?
- **Answer:** Inside `setWorkspace` (`L70-L81`); if `demoUserKey` is omitted (e.g. from `WorkspaceSwitcher`), it resolves the default key from `DEFAULT_DEMO_USER_BY_WORKSPACE`.

#### Snippet 6 — `frontend/src/contexts/ThemeContext.tsx` (`L32-L39`)
```tsx
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    try { window.localStorage.setItem(THEME_STORAGE_KEY, theme) } catch {}
  }, [theme])
```
- **Judge Question:** How does Tailwind know when to apply `dark:` classes?
- **Answer:** `ThemeContext` toggles the `'dark'` CSS class on `document.documentElement` (`<html>`) whenever `theme` changes.

#### Snippet 7 — `frontend/src/services/api/client.ts` (`L23-L36`)
```tsx
function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const useSameOriginProxy =
    !import.meta.env.VITE_API_BASE_URL &&
    typeof window !== 'undefined' &&
    Boolean(window.location?.hostname) &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1'
  if (useSameOriginProxy) return normalizedPath
  return `${API_BASE_URL}${normalizedPath}`
}
```
- **Judge Question:** Why doesn't an external user opening our ngrok URL get `localhost:8000` connection-refused errors?
- **Answer:** On non-localhost hostnames, `useSameOriginProxy` is `true`, so `buildUrl` returns `/api/v1/...` (relative), which `vite.config.ts` proxies to `http://localhost:8000`.

#### Snippet 8 — `frontend/src/services/api/client.ts` (`L50-L59`)
```tsx
  const response = await fetch(buildUrl(path), {
    ...rest,
    headers: {
      Accept: 'application/json',
      ...(hasJsonBody ? { 'Content-Type': 'application/json' } : {}),
      ...(storedDemoUser ? { 'X-NEXORA-Demo-User': storedDemoUser } : {}),
      ...headers,
    },
```
- **Judge Question:** Why don't individual feature files need to manually read `localStorage` for `X-NEXORA-Demo-User`?
- **Answer:** `apiRequest` (`L44`, `L55`) reads `nexora.demo_user` once and attaches `X-NEXORA-Demo-User` on every request, while allowing caller `...headers` to override if needed.

#### Snippet 9 — `frontend/src/services/api/client.ts` (`L69-L77`)
```tsx
  if (!response.ok) {
    const detail = typeof payload === 'object' && payload !== null && 'detail' in payload
      ? (payload as { detail: unknown }).detail
      : payload
    const message = typeof detail === 'string' && detail ? detail : `Request failed with status ${response.status}`
    throw new ApiError(response.status, message, detail)
  }
```
- **Judge Question:** How does FastAPI's `HTTPException(detail=...)` reach the UI?
- **Answer:** `apiRequest` extracts `payload.detail` and throws `ApiError`, which feature error formatters (`formatPlannerApiError`, `formatForecastApiError`) convert into user-friendly banners.

#### Snippet 10 — `frontend/src/pages/WorkspaceSelection/WorkspaceSelectionPage.tsx` (`L64-L66`)
```tsx
  if (hasSavedWorkspace && searchParams.get('select') !== '1') {
    return <Navigate to="/dashboard" replace />
  }
```
- **Judge Question:** Why did `?select=1` get added here?
- **Answer:** Returning users with a saved workspace auto-redirect to `/dashboard`, unless they explicitly click `SYS-01` ("Switch via Page 1"), which navigates to `/?select=1`.

#### Snippet 11 — `frontend/src/pages/Dashboard/DashboardPage.tsx` (`L51-L54`, `L80-L86`)
```tsx
  if (moduleId === 'user-management') {
    if (activeWorkspace !== 'store_manager') return <Navigate to="/dashboard" replace />
    ...
  }
  const visibleCore = getVisibleCoreModules(activeWorkspace)
  const isVisible = visibleCore.some((m) => m.id === moduleId)
  if (!isVisible || !PageComponent) return <Navigate to="/dashboard" replace />
```
- **Judge Question:** Is this frontend check our only security boundary?
- **Answer:** No — this is UI navigation filtering. Real enforcement happens on the backend in `get_request_provenance` (`403` on workspace mismatch/inactive user/role violation).

#### Snippet 12 — `frontend/src/components/navigation/WorkspaceSwitcher.tsx` (`L15-L35`)
```tsx
  const handleChange = (nextWorkspace: WorkspaceId) => {
    setWorkspace(nextWorkspace)
    if (!moduleId) return
    if (moduleId === 'user-management' && nextWorkspace !== 'store_manager') {
      navigate('/dashboard'); return
    }
    ...
    if (!isStillVisible) navigate('/dashboard')
  }
```
- **Judge Question:** What happens if you are on `/dashboard/M14` as Store Manager and switch to Finance Staff?
- **Answer:** `isStillVisible` is `false` (M14 is hidden from `finance_staff`), so `WorkspaceSwitcher` redirects you to `/dashboard`.

#### Snippet 13 — `frontend/src/app/layouts/DashboardLayout.tsx` (`L50-L57`)
```tsx
  useEffect(() => {
    void refreshHeaderAlerts()
    const onUpdated = () => { void refreshHeaderAlerts() }
    window.addEventListener('nexora-alerts-updated', onUpdated)
    return () => window.removeEventListener('nexora-alerts-updated', onUpdated)
  }, [refreshHeaderAlerts])
```
- **Judge Question:** How does the header bell update without prop-drilling from `M14` or `SYS-03`?
- **Answer:** `M14` and `SYS-03` dispatch a custom browser event `nexora-alerts-updated`, and `DashboardLayout` listens and calls `refreshHeaderAlerts()`.

#### Snippet 14 — `frontend/src/app/router/moduleRoutes.tsx` (`L22-L41`)
```tsx
export const MODULE_PAGES: Record<CoreModuleId, ComponentType> = {
  M01: M01Page, M02: M02Page, ..., M18: M18Page,
}
```
- **Judge Question:** Why use `Record<CoreModuleId, ComponentType>` instead of a plain object?
- **Answer:** TypeScript enforces at compile time that all 18 module IDs (`M01`–`M18`) have a registered page component.

#### Snippet 15 — `frontend/src/features/M01-ProductManagement/M01Page.tsx` (`L49-L60`)
```tsx
  useEffect(() => {
    if (entityCtx?.valid && entityCtx.entityType === 'product' && entityCtx.sku) {
      hadContextRef.current = true
      setActiveTab('products'); setSearch(entityCtx.sku); setPage(1)
    } else if (hadContextRef.current) {
      hadContextRef.current = false; setSearch(''); setPage(1)
    }
  }, [entityCtx?.valid, entityCtx?.entityType, entityCtx?.entityId, entityCtx?.sku])
```
- **Judge Question:** Why does `M01Page` use `hadContextRef`?
- **Answer:** When arriving via contextual navigation (`?sku=...`), it pre-fills the search box; when the user clears URL context, `hadContextRef` resets search back to `''` cleanly without wiping normal typing.

#### Snippet 16 — `frontend/src/features/M12-DemandForecasting/hooks/useDemandForecast.ts` (`L74-L84`)
```tsx
  const clampedPredictions: Record<string, number> = {}
  for (const [k, v] of Object.entries(res.predictions ?? {})) {
    clampedPredictions[k] = Math.max(0, Number(v) || 0)
  }
```
- **Judge Question:** Why clamp predictions with `Math.max(0, ...)` on the frontend too?
- **Answer:** Demand quantities cannot be negative; clamping guarantees defensive UI rendering even if raw numeric values are `NaN` or negative.

#### Snippet 17 — `frontend/src/features/M14-PredictivePlanner/hooks/usePredictivePlanner.ts` (`L92-L95`)
```tsx
  const refreshAndEmitAlerts = useCallback(async () => {
    if (refreshing) return
    setRefreshing(true)
    setRefreshError(null)
```
- **Judge Question:** What does `if (refreshing) return` prevent?
- **Answer:** Prevents duplicate concurrent `POST /api/v1/planner/refresh` requests if a user double-clicks the Refresh button.

#### Snippet 18 — `frontend/src/system/UserManagementPage.tsx` (`L45-L56`)
```tsx
  const loadUsers = useCallback(async () => {
    setLoading(true); setError(null)
    try {
      const res = await demoUsersApi.list(false)
      setUsers(res.items)
    } catch (err) { setError(formatApiError(err)) } finally { setLoading(false) }
  }, [])
```
- **Judge Question:** Why pass `false` to `demoUsersApi.list(false)` here vs `true` on `WorkspaceSelectionPage`?
- **Answer:** `WorkspaceSelectionPage` shows only active users (`active_only=true`), whereas `UserManagementPage` shows both active and inactive users (`active_only=false`) so admins can reactivate them.

#### Snippet 19 — `frontend/src/system/AuditHistoryPage.tsx` (`L86-L91`)
```tsx
  const loadLogs = useCallback(async () => {
    if (!isStoreManager) return
    setLogsLoading(true); setLogsError(null)
    try { const resp = await fetchAuditLogs({ ... }, activeWorkspace) ... }
```
- **Judge Question:** Why is `if (!isStoreManager) return` checked before calling `fetchAuditLogs`?
- **Answer:** Prevents non-Store-Manager workspaces from firing guaranteed-`403` audit queries while `SYS-02` displays its access notice.

#### Snippet 20 — `frontend/vite.config.ts` (`L14-L31` excerpt)
```ts
  server: {
    port: 5173, host: 'localhost', open: false,
    allowedHosts: ['.ngrok-free.app', '.ngrok-free.dev', '.ngrok.io'],
    proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true }, ... }
  }
```
- **Judge Question:** Why is `changeOrigin: true` set on the Vite proxy?
- **Answer:** Rewrites the `Host` header to `localhost:8000` when forwarding `/api/*` requests to FastAPI, ensuring seamless local proxying during ngrok demonstrations.

#### 5 Hypothetical Code-Change Questions
1. **What happens if `window.localStorage.setItem(DEMO_USER_STORAGE_KEY, ...)` is removed from `WorkspaceContext.tsx`?** Every protected backend API call loses `X-NEXORA-Demo-User` and returns `HTTP 403`.
2. **What happens if `allowedHosts` is removed from `vite.config.ts`?** Accessing the app via `*.ngrok-free.dev` fails with Vite's blocked-host error.
3. **What happens if `useEffect` in `AppRouter.tsx` omits `return () => { active = false }`?** If `AppRouter` unmounts before `setupApi.getStatus()` resolves, React could attempt `setNeedsSetup(true)` on an unmounted component.
4. **What happens if `if (!isStoreManager) return` is removed in `AuditHistoryPage.tsx`?** Non-admin users would trigger `GET /api/v1/history`, which the backend rejects with `403`, showing an API error instead of clean gating.
5. **What happens if `useCallback` is removed around `loadRecommendations` in `usePredictivePlanner.ts`?** `useEffect([loadRecommendations])` (`L70-L72`) would see a new function reference on every render and enter an infinite fetch loop!

---

## 18. Common Frontend Errors & How NEXORA Handles Them

- **HTTP `403` (Forbidden):** Missing/inactive/mismatched `X-NEXORA-Demo-User` or restricted workspace (e.g., `finance_staff` accessing `M14` or `SYS-02`). `apiRequest` throws `ApiError(403, detail)` and views render `ErrorState`.
- **HTTP `409` (Conflict):** Duplicate SKU/category or concurrent `M14` portfolio refresh (`formatPlannerApiError` shows `"A portfolio refresh is already running..."`).
- **HTTP `422` (Validation Error):** Invalid query/form fields; Pydantic returns field details.
- **HTTP `503` (Service Unavailable):** Backend DB/ML not ready; `BackendStatusBadge` shows degraded/offline state.

---

## 19. Likely Judge Questions & Answers

### Beginner Level (1–20)
1. **What framework is the NEXORA frontend built with?** React 18 + TypeScript + Vite + Tailwind CSS.
2. **Where does the React app mount?** `frontend/src/main.tsx:L7` (`ReactDOM.createRoot(document.getElementById('root')!)`).
3. **Why is there no `App.tsx`?** `main.tsx` mounts `AppProviders` (`AppProviders.tsx`) and `AppRouter` (`AppRouter.tsx`) directly.
4. **What are the two primary pages?** `/` (`WorkspaceSelectionPage.tsx`) and `/dashboard` (`DashboardPage.tsx`), plus `/setup` (`SetupWizardPage.tsx`).
5. **What does `useState` do?** Stores component state across renders (e.g., `products`, `loading`, `error` in `M01Page.tsx`).
6. **What does `useEffect` do?** Runs side effects after render, such as fetching initial data (`WorkspaceSelectionPage.tsx:L39`).
7. **Why do we use `useContext`?** To read `activeWorkspace` (`useWorkspace()`) and `theme` (`useTheme()`) anywhere without prop drilling.
8. **What is JSX?** Syntax extension allowing HTML-like UI markup inside TypeScript `.tsx` files.
9. **What does `npm run typecheck` check?** Runs `tsc --noEmit` to catch TypeScript errors before bundling.
10. **What does `npm run build` produce?** Optimized static production bundles in `frontend/dist/` via `tsc && vite build`.
11. **What is `lucide-react`?** Our icon library (`Building2`, `Package`, `Bell`, `Search`, etc.).
12. **How does dark mode work?** `ThemeContext.tsx:L33` toggles `'dark'` on `document.documentElement`.
13. **What is `localStorage` used for?** Persisting `nexora.workspace`, `nexora.demo_user`, and `nexora.theme`.
14. **Where are reusable buttons, modals, and tables stored?** `frontend/src/components/shared/`.
15. **What does `MODULE_PAGES` in `moduleRoutes.tsx` do?** Maps `'M01'`–`'M18'` to their page components.
16. **Is workspace selection a password login?** No — it is demonstration-level UI context + `X-NEXORA-Demo-User` authorization.
17. **What are the 4 workspaces?** `store_manager`, `inventory_staff`, `purchase_manager`, and `finance_staff`.
18. **How do we test the frontend?** With Vitest (`npm run test`), Testing Library, and `jsdom` (`26` files, `92` tests).
19. **What port does Vite run on?** `5173` (`frontend/vite.config.ts:L15`).
20. **What port does FastAPI run on?** `8000` (`DEFAULT_API_BASE_URL` in `client.ts:L1`).

### Intermediate Level (21–40)
21. **How does `WorkspaceSelectionPage` fetch demo users?** `demoUsersApi.list(true)` (`GET /api/v1/demo-users?active_only=true`) in `useEffect` (`L39-L62`).
22. **What happens if `demoUsersApi.list(true)` fails?** `WorkspaceSelectionPage` shows `demoUsersError` and falls back to `WORKSPACES` cards (`L84-L90`).
23. **Why does `WorkspaceSelectionPage` check `searchParams.get('select') !== '1'`?** To let users return to `/` via `SYS-01` without auto-redirecting back to `/dashboard` (`L64`).
24. **How does `DashboardPage` prevent Finance Staff from opening M14?** `getVisibleCoreModules(activeWorkspace)` excludes `M14` for `finance_staff`, redirecting to `/dashboard` (`L80-L86`).
25. **How does `client.ts` attach `X-NEXORA-Demo-User`?** Reads `localStorage.getItem('nexora.demo_user')` inside `apiRequest` (`L44`, `L55`).
26. **Why is `apiRequest<T>` generic?** So callers get typed responses (e.g., `apiClient.get<DemoUserListResponse>(...)`).
27. **How does `ApiError` parse backend errors?** Extracts `payload.detail` when `!response.ok` (`client.ts:L69-L77`).
28. **Why does `client.ts` check `response.status === 204`?** `204 No Content` has no JSON body (e.g., `DELETE /api/v1/demo-users/{id}`).
29. **How does `WorkspaceSwitcher` handle switching away from a restricted module?** Checks `isStillVisible` (`WorkspaceSwitcher.tsx:L28-L34`) and navigates to `/dashboard` if hidden.
30. **Why do hooks like `usePredictivePlanner` use `useCallback`?** To stabilize async functions passed into `useEffect` dependencies and prevent infinite re-fetch loops.
31. **How does `DashboardLayout` know when `M14` or `SYS-03` updates alerts?** It listens for `window.addEventListener('nexora-alerts-updated', ...)` (`L55`).
32. **What is the difference between `M01` `listProducts` and `M09` `listInventory`?** `M01` manages catalog SKUs/prices/UoMs; `M09` manages the 5 live stock metrics (`Physical`, `Reserved`, `Available`, `Incoming`, `Projected`).
33. **How does `M06` avoid mixing `GBP` and `INR`?** UCI historical data and operational live sales are rendered in separate cards/series with explicit currency formatters (`features/M06-BusinessIntelligence/utils/formatters.ts`).
34. **What does `M14` display when a supplier lead time is missing?** `UNAVAILABLE` (never invents a fallback lead time).
35. **How does `UserManagementPage` prevent deleting the last Store Manager?** The backend returns `409`/`400`, and `formatApiError` (`UserManagementPage.tsx:L20`) displays the error detail.
36. **Why does `AuditHistoryPage` have two tabs (`logs` and `outbox`)?** `logs` shows delivered `audit_logs`; `outbox` shows Tier 2 `audit_outbox` delivery diagnostics (`L61`).
37. **How does `SetupWizardPage` know if setup is needed?** `AppRouter.tsx:L14` calls `setupApi.getStatus()` (`GET /api/v1/setup/status`) on startup.
38. **What happens if you click Refresh twice quickly in `M14`?** `if (refreshing) return` (`usePredictivePlanner.ts:L93`) blocks duplicate requests, and backend `409` is handled by `formatPlannerApiError`.
39. **How does `EntityContextBanner` pass context between modules?** Via URL search params parsed by `parseEntityContext(searchParams)` (`utils/contextualNavigation.ts`).
40. **Why does `M01Page` use `hadContextRef`?** To clear URL-driven SKU search only when navigating away from contextual params, without interfering with manual typing (`M01Page.tsx:L47-L60`).

### Advanced Level (41–60)
41. **Trace a click on `M14` "Refresh Portfolio" from UI to DB and back.** `PredictivePlannerView` → `usePredictivePlanner.refreshAndEmitAlerts` (`L92`) → `plannerApi.refreshPlannerPortfolio` → `POST /api/v1/planner/refresh` → `get_request_provenance` validates `DemoUser` → `planner_service.refresh_portfolio` evaluates active SKUs & inserts `alerts` + `audit_logs` → returns `PlannerRefreshResponse` → dispatches `nexora-alerts-updated` → `DashboardLayout` updates bell count.
42. **Why does `client.ts` keep `API_BASE_URL = 'http://localhost:8000'` while still working over ngrok?** `foundation.test.tsx:L230` and local dev expect `API_BASE_URL` to be `'http://localhost:8000'`, while `buildUrl()` (`client.ts:L26-L34`) switches to relative paths on non-localhost origins so Vite proxies `/api/*`.
43. **Why did we add `allowedHosts` in `vite.config.ts`?** Vite 6 blocks requests whose `Host` header isn't `localhost` unless explicitly whitelisted (`.ngrok-free.app`, `.ngrok-free.dev`, `.ngrok.io`).
44. **What happens when `/api/v1/setup/status` is called via ngrok?** The backend restricts `/api/v1/setup/*` to localhost and returns `403`, which `AppRouter.tsx:L21` catches silently so the public demo works.
45. **How does the frontend guarantee no data leakage in `M12`?** The frontend doesn't compute features; it sends SKU/horizon requests to FastAPI, where `historical_data_service` & `.joblib` models use shifted lag/rolling features, and `useDemandForecast.ts` clamps outputs with `Math.max(0, ...)`.
46. **How does `WorkspaceContext` handle `localStorage` errors in restricted browsers?** Wraps `getItem`/`setItem` in `try/catch` (`WorkspaceContext.tsx:L23-L30`, `L75-L80`).
47. **How does `AppRouter` prevent stale async updates on unmount?** Uses `let active = true` + cleanup `return () => { active = false }` (`AppRouter.tsx:L13-L26`).
48. **What happens if `DemoUser` is deactivated in `UserManagementPage` while another tab is using that user?** Subsequent API calls from that tab send `X-NEXORA-Demo-User`, and `validate_demo_user_workspace` rejects them with `HTTP 403`.
49. **Why does `reportsApi.ts:L55` use `fetch` directly for `/api/v1/reports/export`?** To stream/download raw CSV/JSON blobs with `Content-Disposition` rather than parsing JSON via `apiRequest`.
50. **How does `M01Page` handle `503` if M09 or SYS-02 is unavailable?** `formatM01ApiError` surfaces the `503` detail in `actionError`/`error` without crashing the page.
51. **Why is `MODULE_PAGES` typed as `Record<CoreModuleId, ComponentType>`?** Compile-time guarantee that adding `M19` to `CoreModuleId` would fail `tsc` until a page is registered.
52. **How does `Sidebar.tsx` stay in sync with `DashboardPage.tsx`?** Both call `getVisibleCoreModules(activeWorkspace)` and `getVisibleSupportingCapabilities(activeWorkspace)` from `utils/modules.ts`.
53. **Why does `DashboardLayout` use `useCallback` on `refreshHeaderAlerts`?** Because `refreshHeaderAlerts` is in the dependency array of `useEffect` (`L57`); without `useCallback`, the event listener would re-subscribe on every render.
54. **What is the role of `ConfirmDialog` in `M01` and `M08`?** Prevents accidental destructive/irreversible actions (deactivating products or discontinuing SKUs) by requiring explicit user confirmation.
55. **How does `M08` enforce that `Discontinued` is never automatic?** Only the explicit `DiscontinueConfirmModal` calls `POST /api/v1/intelligence/lifecycle/{product_id}/discontinue` (`Store Manager` only).
56. **How does `M11` separate simulation from actual PO creation?** `SimulatorPanel` calls stateless `POST /api/v1/simulator/calculate`, whereas `PurchaseOrderFormModal` creates a `draft` PO via `POST /api/v1/purchase-orders`.
57. **How does `M17` handle payment retries safely?** Sends an `idempotency_key` so retrying a payment request replays safely instead of double-charging.
58. **How does `M18` support split shipments?** `CreateShipmentModal` submits selected `order_item_id` quantities to `POST /api/v1/shipping`, allowing `1:N` shipments per order.
59. **What happens if a route like `/dashboard/M99` is entered in the URL?** `isVisible` is `false` in `DashboardPage.tsx:L81`, so `<Navigate to="/dashboard" replace />` redirects cleanly.
60. **What is the single most important takeaway about NEXORA's frontend architecture?** It is a cleanly layered, type-safe React SPA where `WorkspaceContext` + `client.ts` handle provenance, `modules.ts` + `DashboardPage` handle contextual navigation, and FastAPI handles all business invariants, ML inference, and MySQL persistence.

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
