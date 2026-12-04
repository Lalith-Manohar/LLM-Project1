# NEXORA Frontend Integration Guide

> **Current integration update — 5 December 2026:** The consolidated navigation shell and contextual navigation utilities/components already exist. Inspect `src/utils/modules.ts`, `src/utils/contextualNavigation.ts`, `src/components/navigation/Sidebar.tsx`, `src/components/shared/RelatedModulesMenu.tsx`, `src/components/shared/EntityContextBanner.tsx`, and `src/pages/Dashboard/ConsolidatedTabPage.tsx` before adding navigation or context code. Do not recreate these shared components. See [current release status](../docs/IMPLEMENTATION_STATUS_2026-12-05.md).


This guide explains how module developers build and integrate their assigned NEXORA module (`M01`–`M18`) on top of the shared frontend skeleton.

## 1. Ownership Boundary

- **Shared Frontend Team owns:** Application shell (`DashboardLayout`), navigation (`Sidebar`, `WorkspaceSwitcher`), `WorkspaceContext`, `ThemeContext`, design tokens (`globals.css`), shared UI components (`src/components/shared/`), system capability scaffolds (`src/system/`), API client (`src/services/api/client.ts`), and global routing (`src/app/router/`).
- **Module Developers own:** Everything inside their assigned `src/features/Mxx-.../` folder.
- **Coordination rule:** Do **not** modify shared layout, navigation, theme, or module ownership files without team coordination.

---

## 2. Architecture & Folder Structure

```text
frontend/src/
  app/
    layouts/DashboardLayout.tsx
    providers/AppProviders.tsx
    router/AppRouter.tsx
    router/moduleRoutes.tsx
  components/
    navigation/{Sidebar.tsx, WorkspaceSwitcher.tsx}
    shared/{Button,Card,Input,Select,Modal,ConfirmDialog,Table,StatusBadge,PageHeader,LoadingSpinner,Skeleton,EmptyState,ErrorState,ModulePlaceholder,BackendStatusBadge,index}.ts(x)
  contexts/{ThemeContext.tsx, WorkspaceContext.tsx}
  features/
    M01-ProductManagement/M01Page.tsx
    ...
    M18-ShippingDelivery/M18Page.tsx
  system/{UserManagementPage.tsx, AuditHistoryPage.tsx, NotificationsPage.tsx, ReportsExportsPage.tsx}
  workspaces/WorkspaceDashboard.tsx
  services/api/{client.ts, healthApi.ts}
  hooks/useBackendHealth.ts
  types/{api.ts, workspace.ts}
  utils/{cn.ts, modules.ts}
  styles/globals.css
```

---

## 3. Replacing a Module Placeholder & Adding Module Files

1. Open your assigned entry file (for example, `src/features/M01-ProductManagement/M01Page.tsx`).
2. Replace `ModulePlaceholder` with your module UI using `PageHeader` and shared components.
3. Organize your internal code inside your feature folder using optional subfolders as needed:
   - `components/` — module-specific UI components
   - `hooks/` — module-specific React hooks
   - `services/` — module-specific API calls wrapping `apiClient`
   - `types/` — module-specific TypeScript interfaces
   - `styles/` — module-specific CSS if ever needed

---

## 4. Registering Module Routes

All 18 modules are already registered in `src/app/router/moduleRoutes.tsx` under `/dashboard/M01` through `/dashboard/M18`. Because `MxxPage.tsx` is already mapped in `MODULE_PAGES`, you can build your entire module without editing `AppRouter.tsx` or `moduleRoutes.tsx`. If your module needs internal sub-views, manage them inside your `MxxPage.tsx` (e.g., via local state).

---

## 5. Using Shared Components & Theme Tokens

Import shared components from `@/components/shared`:
`Button`, `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `Input`, `Select`, `Modal`, `ConfirmDialog`, `Table`, `StatusBadge`, `PageHeader`, `LoadingSpinner`, `Skeleton`, `EmptyState`, `ErrorState`, `BackendStatusBadge`.

All shared components support **Light** and **Dark** themes automatically. If you write custom Tailwind classes in your module, include `dark:` variants or use the CSS variables in `src/styles/globals.css` (`--nx-bg-app`, `--nx-bg-surface`, `--nx-border`, `--nx-text-primary`, `--nx-text-secondary`).

---

## 6. Connecting to the Shared Fetch API Client & States

Use `apiClient` from `@/services/api/client.ts` (configured via `VITE_API_BASE_URL`, defaulting to `http://localhost:8000`):

```ts
import { apiClient, ApiError } from '@/services/api/client'
```

- **Loading state:** Render `LoadingSpinner` or `Skeleton` while awaiting `apiClient`.
- **Error state:** Catch `ApiError` (`error.status`, `error.message`, `error.detail`) and render `ErrorState` with an `onRetry` callback.
- **Empty state:** Render `EmptyState` when lists return `0` items.

---

## 7. Workspace Ownership & Coordination

Authoritative workspace visibility (`store_manager`, `inventory_staff`, `purchase_manager`, `finance_staff`) is centralized in `src/utils/modules.ts`. Never hardcode workspace checks inside module components or treat workspace selection as backend authentication/security.

**Shared files requiring team coordination before editing:**
`frontend/package.json`, `src/app/router/*`, `src/app/layouts/DashboardLayout.tsx`, `src/components/navigation/*`, `src/components/shared/*`, `src/contexts/*`, `src/services/api/client.ts`, `src/utils/modules.ts`, `src/types/workspace.ts`, `src/styles/globals.css`.

---

## 8. Running Tests & Builds

From `frontend/`:

```bash
npm run typecheck
npm test
npm run build
```
