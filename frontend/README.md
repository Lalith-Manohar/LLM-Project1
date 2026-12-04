# NEXORA Frontend — React + TypeScript + Vite SPA

> **Current frontend implementation — 5 December 2026:** The dashboard now uses five expandable groups and eleven consolidated workflow tabs at `/dashboard/tab/:tabId`; inner module selection is reflected in `?module=`. Legacy `/dashboard/M01`–`/dashboard/M18` routes remain supported. Contextual navigation carries product, supplier, customer, sales-order, and purchase-order context. M02 is shared by Catalog & Suppliers and Procurement & Planning. Workspace filtering is UI navigation context, not backend RBAC. Current status: [release implementation matrix](../docs/IMPLEMENTATION_STATUS_2026-12-05.md).


## 1. Overview
This directory holds the unified **Two-Page Single Page Application (SPA)** for **NEXORA**:
- **`/`** — Stakeholder Workspace Selection (`Store Manager (Admin)`, `Inventory Staff`, `Purchase Manager`, `Finance Staff`)
- **`/dashboard`** & **`/dashboard/:moduleId`** — Unified Operational Dashboard with workspace-filtered navigation and in-header Workspace Switcher
- **`/setup`** — Local-only MySQL First-Time Setup Wizard

Only implemented modules (`M01`, `M02`, `M03`, `M04`, `M05`, `M06`, `M08`, `M12`, `M14`) are shown in navigation (`src/utils/modules.ts`).

## 2. Technology Stack
- **React 18 + TypeScript 5 + Vite 6**
- **Tailwind CSS** + **Lucide React** icons
- **React Router v6** (`src/app/router/AppRouter.tsx`)
- **Workspace Context** (`src/contexts/WorkspaceContext.tsx`, sends `X-NEXORA-Workspace` provenance header)
- **Typed Fetch Client** (`src/services/api/client.ts`)
- **Vitest + React Testing Library** (`tests/*.test.tsx`)

## 3. Running & Building
Recommended: run `.\start.ps1` from the repository root (`D:\Nexora\NEXORA-FINAL`) so MySQL `nexora_db` and the FastAPI backend are started automatically.

For standalone frontend checks:
```powershell
cd frontend
npm install
npm run typecheck
npm test
npm run build
```
