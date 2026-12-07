# NEXORA — Frontend Viva Cheatsheet (Last-Minute Revision)

## 1. 30-Second Architecture Summary
- **Stack:** React 18 + TypeScript + Vite + Tailwind CSS + React Router v6 + Lucide Icons + Vitest.
- **Two-Page Rule:** `/` (`WorkspaceSelectionPage`) and `/dashboard` (`DashboardPage`, with `/dashboard/:moduleId` and `/dashboard/tab/:tabId`), plus `/setup` (`SetupWizardPage`).
- **State:** `WorkspaceContext` (`nexora.workspace`, `nexora.demo_user` in `localStorage`) and `ThemeContext` (`nexora.theme`).
- **API Layer:** `frontend/src/services/api/client.ts` (`apiRequest<T>`, `ApiError`, automatic `X-NEXORA-Demo-User` header, relative-URL same-origin proxy when accessed via ngrok).
- **Modules:** `M01`–`M18` in `frontend/src/features/`, `SYS-01`–`SYS-04` in `frontend/src/system/`.

---

## 2. 42 Frontend Viva Questions & Answers

### A. Basic React, TypeScript & Vite (1–12)
1. **What is `main.tsx`?** The entry point (`frontend/src/main.tsx`) that mounts `<AppProviders><AppRouter /></AppProviders>` into `#root`.
2. **Why is there no `App.tsx`?** Startup wiring is cleanly split into `AppProviders.tsx` (contexts + router) and `AppRouter.tsx` (route definitions + setup gate).
3. **Why did we use TypeScript?** Compile-time type checking on props, `WorkspaceId` unions, and API response shapes matching Pydantic v2 schemas.
4. **What does `npm run typecheck` do?** Runs `tsc --noEmit` to verify all TypeScript types without emitting JS files.
5. **What does `npm run build` do?** Runs `tsc && vite build` to produce optimized static chunks in `frontend/dist/`.
6. **How does Tailwind CSS work in NEXORA?** Utility classes style components; `ThemeContext` toggles the `dark` class on `<html>` for dark mode.
7. **What is `@/` in imports?** A path alias configured in `vite.config.ts` pointing to `frontend/src/`.
8. **Why use `useEffect` with an `active` boolean flag?** Prevents calling `setState` on an unmounted component if an async API call resolves late (e.g., `WorkspaceSelectionPage.tsx`).
9. **What is `useContext` used for?** Reading global workspace (`useWorkspace()`) and theme (`useTheme()`) anywhere in the tree.
10. **What happens if `useWorkspace()` is called outside `WorkspaceProvider`?** It throws `'useWorkspace must be used within a WorkspaceProvider'`.
11. **What testing tools does the frontend use?** Vitest (`vitest run`), `@testing-library/react`, `@testing-library/jest-dom`, and `jsdom` (`26` files, `92` tests).
12. **How are icons rendered?** Via `lucide-react` (bundled into its own `icons` chunk in `vite.config.ts`).

### B. Routing, Workspaces & Demo-User Authz (13–24)
13. **How many primary pages does NEXORA have?** Strictly two: `/` (`WorkspaceSelectionPage`) and `/dashboard` (`DashboardPage`), plus `/setup` for first-run DB initialization.
14. **Is NEXORA workspace selection real authentication?** No. There are no passwords, login forms, or JWTs. It is UI operational context + demonstration-level authorization (`X-NEXORA-Demo-User` + `X-NEXORA-Workspace`).
15. **How does `WorkspaceSelectionPage` load users?** Calls `demoUsersApi.list(true)` (`GET /api/v1/demo-users?active_only=true`).
16. **What happens if `/api/v1/demo-users` fails on `/`?** It displays a fallback error message and renders default `WORKSPACES` cards without silently bypassing backend authorization.
17. **What does `?select=1` on `/` do?** Allows switching workspaces via `/` even when `hasSavedWorkspace` is already `true` (used by `SYS-01`).
18. **How does `DashboardPage` block unauthorized modules for a workspace?** It checks `getVisibleCoreModules(activeWorkspace)` from `utils/modules.ts`; if disallowed, it redirects `<Navigate to="/dashboard" replace />`.
19. **Who can access `UserManagementPage` (`/dashboard/user-management`)?** Only `store_manager` (`Store Manager (Admin)`).
20. **Who can access `M14 Predictive Planner`?** `store_manager`, `inventory_staff`, and `purchase_manager` (hidden from `finance_staff`).
21. **Who can access `M03 Customer Management` and `M04 Sales Management`?** `store_manager` and `finance_staff`.
22. **How does `DashboardLayout` stay updated when alerts change?** It listens to `window.addEventListener('nexora-alerts-updated', ...)` and calls `alertsApi.listAlerts`.
23. **How does `WorkspaceSwitcher` work?** Calls `setWorkspace(nextId)` in `WorkspaceContext`, updating React state, `localStorage`, and all downstream API headers.
24. **What happens if someone edits `localStorage` to spoof a workspace?** The backend `get_request_provenance` compares `X-NEXORA-Workspace` against the persisted `DemoUser.assigned_workspace` in MySQL and rejects mismatches with `HTTP 403`.

### C. API Client, Error Handling & ngrok (25–34)
25. **Where are all HTTP requests centralized?** `frontend/src/services/api/client.ts` (`apiRequest<T>` and `apiClient.get/post/put/patch/delete`).
26. **How does `client.ts` attach `X-NEXORA-Demo-User`?** Reads `localStorage.getItem('nexora.demo_user')` and merges it into request headers automatically.
27. **How does `ApiError` handle backend failures?** Reads `payload.detail` from FastAPI's JSON error body and throws `ApiError(response.status, message, detail)`.
28. **How does `client.ts` handle `204 No Content`?** Returns `undefined` without calling `response.json()` (e.g., `DELETE /api/v1/demo-users/{id}`).
29. **Why did we add `server.proxy` to `vite.config.ts`?** So a single public ngrok URL (`https://*.ngrok-free.dev`) can serve the React app AND proxy `/api`, `/health`, `/ready` to `http://localhost:8000` without CORS errors.
30. **How does `buildUrl` in `client.ts` support both local dev and ngrok?** On `localhost` it uses `http://localhost:8000`; on external hosts (when `VITE_API_BASE_URL` is unset) it uses relative `/api/...` paths so Vite proxies them.
31. **Why did `vite.config.ts` add `allowedHosts`?** Vite 6 blocks unrecognized `Host` headers (like `*.ngrok-free.dev`) by default unless allowed.
32. **What happens when `/api/v1/setup/status` is called through ngrok?** The backend returns `403` (`Database setup endpoints are restricted to local host access`), and `AppRouter` catches it gracefully so the public demo continues normally.

### D. Modules, ML Integration & System Pages (35–42)
33. **Does the frontend run `.joblib` ML models?** No. It sends HTTP requests via `forecastApi.ts` (`M12`) and `plannerApi.ts` (`M14`) to FastAPI, which runs inference in Python.
34. **What 5 inventory metrics does `M09` display?** Physical Stock, Reserved Stock, Available Stock (`Physical - Reserved`), Incoming Stock (approved POs only), and Projected Available Stock (`Available + Incoming`).
35. **How does `M06` separate currencies?** UCI Historical sales are strictly displayed in `GBP`, while live operational sales are in `INR`.
36. **How does `M14` handle a SKU with no supplier lead time?** Displays `UNAVAILABLE` for lead-time-based replenishment risk (never invents a lead time).
37. **How does `M14` handle concurrent refresh clicks?** `formatPlannerApiError` catches `HTTP 409` and informs the user a refresh is already running.
38. **What does `SYS-02` (`AuditHistoryPage.tsx`) show?** Cross-module `audit_logs` and outbox diagnostics (restricted to `store_manager`).
39. **What does `SYS-03` (`NotificationsPage.tsx`) do?** Lists smart alerts with severity filtering and acknowledge/resolve actions.
40. **What does `SYS-04` (`ReportsExportsPage.tsx`) do?** Previews domain reports and exports formula-safe CSV / redacted JSON.
41. **What is `contextualNavigation.ts`?** Helper utilities powering `EntityContextBanner` and `RelatedModulesMenu` to jump between related records (e.g., Product → Inventory/Forecast/Planner).
42. **What happens if `SetupWizard` reports `needs_setup: true`?** `AppRouter.tsx` locks all routes to `SetupWizardPage` until MySQL setup and migrations complete.
