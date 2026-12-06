# NEXORA — Submission Presentation & Demonstration Guide

- **Baseline:** main at eca18aff4c436fa81868a45d9786e1a97196da0c
- **Audience:** Academic mentor, evaluator or review panel

## 1. One-minute explanation

NEXORA is an integrated retail management and intelligence system. It connects catalog, suppliers, customers, sales, orders, inventory, procurement, demand forecasting, lifecycle intelligence, returns, finance and shipping. A React frontend communicates with a FastAPI backend, which coordinates MySQL persistence and Python-based machine-learning inference. Forecasts and risk indicators support staff decisions; consequential purchasing and operational actions remain human-governed.

## 2. Architecture

- **Frontend:** React 18 + TypeScript + Vite, React Router, Tailwind CSS and Lucide icons.
- **Backend:** Python, FastAPI, Pydantic and SQLAlchemy.
- **Database:** MySQL 8 / InnoDB with Alembic-managed schema.
- **ML:** pandas, NumPy, scikit-learn and joblib; inference is served through FastAPI, not the browser.
- **Testing:** pytest for backend behavior; Vitest and Testing Library for frontend behavior.

~~~mermaid
flowchart LR
  U[User] --> FE[React + TypeScript]
  FE -->|HTTP / JSON| API[FastAPI]
  API --> SVC[Domain services]
  SVC --> DB[(MySQL 8 / InnoDB)]
  SVC --> ML[Python ML inference]
  ML --> HIST[UCI historical data + model artifacts]
~~~

## 3. Suggested demonstration sequence

Use a seeded demo environment with backend, frontend and MySQL already running. Do not run destructive setup or seed operations during a live presentation unless the database target is confirmed.

1. **Workspace selection:** Explain the four demonstration workspaces and clarify that they are operational UI/provenance contexts, not full authentication.
2. **Catalog (M01):** Show product search/details, categories and operational prices vs unpriced historical rows.
3. **Suppliers (M02) and procurement (M11):** Show supplier terms and human-governed purchase planning.
4. **Orders and inventory (M05/M09/M10):** Explain reservations, available stock, incoming stock and movement history.
5. **Sales and BI (M04/M06/M07):** Show separation between historical UCI analysis (GBP) and operational sales (INR).
6. **Lifecycle and forecasting (M08/M12):** Show lifecycle state and 7/15/30/90-day forecasts.
7. **Predictive planner (M14):** Show how stock, demand and supplier lead time contribute to risk categories. Do not claim it autonomously places orders.
8. **Returns, finance and shipping (M16/M17/M18):** Demonstrate traceable operational records.
9. **SYS-02/SYS-03/SYS-04:** If demo data exists, show audit history, alerts and reports; explain instrumentation/publisher qualifications.

Prefer one connected business scenario over clicking every screen.

## 4. Scenario to narrate

“A store identifies a product whose forecasted demand and available stock indicate replenishment risk. Inventory and purchase staff inspect the recommendation and supplier lead time, then use purchase planning to prepare a purchase order. Staff review and approve the purchase. When goods arrive, inventory changes through recorded receipt and movement workflows. Customer orders, sales, invoices, returns and internal shipment records continue through the same operational data model. Managers can review analytics and reporting to understand what happened.”

This is a workflow narrative, not a claim that all steps are autonomously orchestrated.

## 5. Important technical explanations

### Historical vs operational data
- UCI Online Retail II is historical (2009–2011) and GBP-denominated.
- Current operational showcase transactions/prices use INR.
- Historical catalog rows without current operational prices are labelled “Unpriced (Historical)”; they are not free products.
- CSV inference does not imply a full historical transaction import into MySQL.

### Forecasting and planning
- NEXORA supports 7-, 15-, 30- and 90-day horizons.
- The browser calls FastAPI; Python services use model artifacts.
- Offline training and online inference are separate.
- Experimental model paths are isolated from production.
- Forecasts inform human decisions; they do not dispatch supplier orders or apply price markdowns.

### Workspace context and security
Workspace profiles shape navigation and attach provenance context. They are not password login, JWT authentication or comprehensive server-enforced RBAC. Production deployment to untrusted users requires identity-backed authentication and authorization.

### Shipping scope
M18 supports internal pick/pack/dispatch and split shipments. External carrier APIs and government e-way bill generation are excluded.

## 6. Safe verification claims

- The repository contains a FastAPI backend, React frontend, migrations through 0008_demo_users and 18 core modules plus four supporting capabilities.
- The dedicated M18 acceptance report records 7/7 tests passing on MySQL 8.0.46 / InnoDB, including split-shipment concurrency.
- Earlier recorded frontend verification reported 96/96 Vitest tests, TypeScript checking and production build passing. These are historical results, not a rerun at this documentation baseline.
- Do not say the entire backend suite passes unless one clean full-suite run at the stated commit has been executed and recorded.
- Do not generalize the M18 MySQL result to every MySQL locking path.

## 7. Likely evaluator questions

**Why FastAPI?** Typed request/response validation, OpenAPI generation and a natural integration point for Python ML services.

**Why MySQL?** Retail workflows require durable relational records, constraints and transactional consistency across orders, inventory, procurement, returns, finance and shipping.

**Why separate UCI history from operational data?** The dataset is historical and GBP-denominated; current operational records use INR. Mixing them without provenance and currency handling would corrupt interpretation.

**Does the system automatically order from suppliers?** No. Planner and simulator support decision-making; purchasing remains human-governed.

**Is workspace selection authentication?** No. It is a demonstration workspace/provenance context, not identity-backed access control.

**How is overselling prevented in split shipments?** The shipping service applies transactional checks/locking. The dedicated MySQL acceptance test exercised concurrent attempts and verified one success, one rejection and no oversell.

**What is the difference between M12 and M14?** M12 forecasts demand. M14 combines demand with inventory and supplier lead-time context to evaluate replenishment risk.

**What would you improve next?** Complete row-level API/schema/feature documentation audits, close remaining MySQL concurrency and audit-coverage gaps, improve production identity security and continue E2E acceptance testing.

## 8. Before presenting

- Confirm startup and readiness.
- Confirm the intended demo database and expected demo records.
- Check workspace profiles and visible navigation.
- Test the exact records/screens to be shown.
- Avoid first-time migrations, large imports, retraining or optional seeds during the presentation.
- Have a fallback explanation if an optional intelligence table is empty.
- Never display secrets, connection strings, personal data or local environment files.

## 9. Closing statement

“NEXORA connects retail operations with historical demand intelligence in one modular platform. Its value is not only the forecasting model, but the way forecasts, inventory, purchasing, finance and fulfillment connect through consistent data and human-governed workflows. The implementation provides the operational and intelligence foundation, while documented verification and security limitations define the next engineering steps.”
