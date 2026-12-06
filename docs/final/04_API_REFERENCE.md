# 04 — API Reference

All backend APIs are served by FastAPI (`backend/app/main.py`) with interactive OpenAPI documentation at `/docs` and `/redoc`. The application exposes **124 OpenAPI paths** under `/api/v1` plus root probes.

## 1. Common Headers, Provenance, and Security Notice

> [!WARNING]
> **`X-NEXORA-Workspace` is client-supplied workspace context, NOT server-authenticated identity.**
> Sending `X-NEXORA-Workspace: store_manager` attributes actions and passes workspace-scoped governance checks (such as `/api/v1/history`, `/api/v1/reports`, and `/api/v1/settings/*`), but NEXORA currently has **no server-side user authentication, session/JWT verification, or identity-backed RBAC**.

- **Request Headers:**
  - `X-NEXORA-Workspace`: `store_manager` | `inventory_staff` | `purchase_manager` | `finance_staff` (UI operational context).
  - `X-Correlation-ID`: Optional trace identifier propagated into `audit_logs` and response metadata (auto-generated if omitted).
- **Standard Status Codes:** `200 OK`, `201 Created`, `403 Forbidden` (workspace governance rejection), `404 Not Found`, `405 Method Not Allowed` (immutable endpoints), `409 Conflict` (state/idempotency/governance conflict), `422 Unprocessable Entity` (Pydantic/bound validation), `503 Service Unavailable` (database unavailable / unconfigured).

---

## 2. Endpoint Inventory by Module

### General & Setup (`backend/app/main.py`, `setup.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /`, `GET /health`, `GET /api/v1/health` | Service metadata and liveness probe | Read | Returns `200` when FastAPI is running |
| `GET /ready`, `GET /api/v1/ready` | ML, historical CSV, and MySQL readiness probe | Read | Returns `degraded` when MySQL is unavailable |
| `GET /api/v1/setup/status` | Local MySQL setup status | Read | Setup wizard |
| `POST /api/v1/setup/test-connection`, `/configure`, `/create-database`, `/migrate`, `/verify` | Local MySQL setup wizard actions | Mutate | Local dev setup only |

### M01 — Product & Category Management (`products.py`, `categories.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/categories`, `GET /api/v1/categories/{category_id}` | List / retrieve categories | Read | Filterable |
| `POST /api/v1/categories`, `PUT /api/v1/categories/{category_id}`, `PATCH .../status` | Create, update, activate/deactivate category | Mutate | Tier 2 `audit_outbox` |
| `GET /api/v1/products`, `GET /api/v1/products/{product_id}` | List / retrieve catalog SKUs | Read | Search, filter, sort, paginate |
| `POST /api/v1/products` | Create SKU + atomic initial `inventory` row | Mutate | Tier 2 `audit_outbox` |
| `PUT /api/v1/products/{product_id}`, `PATCH .../status` | Update SKU or soft-toggle `is_active` | Mutate | Protects `Discontinued` SKUs |
| `GET / POST /api/v1/products/{product_id}/uom-conversions` | List or immediately roll over UoM conversion (`DDR-06`) | Read/Mutate | Uses `FOR UPDATE` on MySQL; Tier 1 audit |

### M02 — Supplier Management (`suppliers.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/suppliers`, `GET /api/v1/suppliers/{supplier_id}` | List / retrieve suppliers | Read | Filterable |
| `POST /api/v1/suppliers`, `PUT /api/v1/suppliers/{supplier_id}`, `PATCH .../status` | Create, update, toggle supplier status | Mutate | `SupplierService` CRUD not audited in `audit_logs` |
| `GET / POST /api/v1/suppliers/{supplier_id}/products`, `PUT / PATCH .../products/{mapping_id}` | Manage supplier-product mappings & lead times | Read/Mutate | Mapping mutations emit Tier 2 `audit_outbox` |
| `GET /api/v1/suppliers/lead-time/{product_id}` | Resolve hierarchical lead time (`DDR-01`/`DDR-07`) | Read | `supplier_products` → `suppliers` → `unavailable` |

### M03 — Customer Management (`customers.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/customers`, `GET /api/v1/customers/{customer_id}` | List / retrieve customers | Read | No `DELETE` route |
| `POST /api/v1/customers`, `PUT /api/v1/customers/{customer_id}`, `PATCH .../status` | Create, update, activate/deactivate customer | Mutate | Tier 2 `audit_outbox`; protects shared guest record |

### M04 — Sales & M05 — Orders (`sales.py`, `orders.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/sales`, `GET /api/v1/sales/summary`, `GET /api/v1/sales/{sale_id}` | List sales (`uci_historical` vs `operational`), summary, detail | Read | Currency-isolated (`GBP` vs `INR`) |
| `POST /api/v1/sales`, `POST /api/v1/sales/{sale_id}/reverse` | Direct operational sale or compensating reversal | Mutate | Tier 2 create; Tier 1 reversal |
| `GET /api/v1/orders`, `GET /api/v1/orders/{order_id}`, `POST /api/v1/orders`, `PUT /api/v1/orders/{order_id}` | List, view, draft, update orders | Read/Mutate | Drafts do not reserve stock |
| `POST /api/v1/orders/{order_id}/confirm`, `/fulfill`, `/cancel`, `/fulfillments/{fulfillment_id}/reverse` | Confirm (reserves stock), partial/full fulfill, cancel, or reverse batch | Mutate | Tier 1 fail-closed audit |

### M06 — Business Intelligence & M07 — Seasonal Demand (`analytics.py`, `seasonality.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/analytics/summary`, `/timeseries`, `/countries`, `/sku-rankings`, `/comparisons` | KPI summary, time series, country breakdown, rankings, MoM/QoQ/YoY | Read | Strictly separates `GBP` UCI vs `INR` operational |
| `GET /api/v1/intelligence/seasonality/heatmap`, `/day-of-week`, `/monthly`, `/compare` | `12x7` heatmap, weekday patterns, monthly indices, period comparison | Read | Clean `gross_sales` stream |

### M08 — Product Lifecycle Intelligence (`lifecycle.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/intelligence/lifecycle`, `GET .../{product_id}`, `GET .../{product_id}/history` | Portfolio distribution, SKU detail (`first_observed_sales_date`, `sku_age_anchor_source`), snapshot history | Read | UCI anchored to `2011-12-09` |
| `POST /api/v1/intelligence/lifecycle/evaluate` | Evaluate lifecycle stages with `DDR-08` hysteresis | Mutate | Never auto-assigns `Discontinued` |
| `PATCH /api/v1/intelligence/lifecycle/{product_id}/discontinue` | Explicit Store Manager manual discontinuation | Mutate | `store_manager` workspace, idempotent, Tier 1 audit |
| `GET /api/v1/intelligence/dead-stock` | Active dormant inventory valuation | Read | `EXCL-04` read-only |
| `GET / PUT /api/v1/settings/lifecycle`, `POST /api/v1/settings/lifecycle/reset` | Bounded lifecycle threshold configuration | Read/Mutate | Forward-only; `store_manager` governance |

### M09 — Inventory Control & M10 — Stock Movements (`inventory.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/inventory`, `GET /api/v1/inventory/{product_id}` | Five-metric stock master (`Physical`, `Reserved`, `Available`, `Incoming`, `Projected`) | Read | `DDR-03` |
| `POST /api/v1/inventory/adjustments`, `PUT /api/v1/inventory/{product_id}/settings` | Audited stock adjustment or min-stock/safety-factor update | Mutate | Tier 1 fail-closed audit |
| `GET /api/v1/inventory/movements`, `GET /api/v1/inventory/{product_id}/movements` | Read-only immutable `inventory_movements` ledger (`M10`) | Read | Filter, sort, paginate |

### M11 — Procurement & Simulator (`purchase_orders.py`, `simulator.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/simulator/calculate` | Stateless what-if procurement simulation | Read/Calc | Does not create PO |
| `GET / POST / PUT /api/v1/purchase-orders*`, `/submit`, `/approve`, `/reject`, `/cancel`, `/receive` | Full PO lifecycle under `DDR-09` governance and atomic receipt | Read/Mutate | Tier 1/2 audited; `EXCL-03` no auto dispatch |
| `GET / PUT /api/v1/settings/procurement` | Bounded procurement approval limit settings | Read/Mutate | `store_manager` governance |

### M12 — Demand Forecasting, M13 — Price & Revenue, M14 — Predictive Planner, M15 — Anomalies
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/forecast/horizons`, `/model-info`, `/model-metrics`, `/evaluation-comparison`, `/store-wide` | Phase 1 production metadata & macro views | Read | Read-only `.joblib` models |
| `POST /api/v1/forecast/`, `/predict`, `POST /api/v1/experimental/forecast*`, `GET /api/v1/experimental/ready` | Production & isolated Task 12 experimental inference | Read/Calc | Task 12 isolated |
| `GET /api/v1/forecast/catalog-skus`, `/sku/{sku_id}`, `/history/{product_id}`, `GET /api/v1/intelligence/demand-quarantine` | Operational + UCI SKU forecast lookup, history, quarantine | Read | `DDR-06` |
| `POST /api/v1/forecast/operational/predict`, `/b2b-aggregate`, `/retrain` | Persist operational forecast, aggregate B2B demand, retrain CLI/job | Mutate | Uses `GET_LOCK` on MySQL; `retrain` Tier 1 audited |
| `GET /api/v1/intelligence/price-distribution`, `/price-correlation`, `/revenue-contribution` | `M13` read-only price/revenue analytics (`EXCL-04`) | Read | No automated markdowns |
| `GET /api/v1/planner/recommendations`, `POST /api/v1/planner/evaluate-sku`, `POST /api/v1/planner/refresh`, `POST /api/v1/inventory/recommend` | `M14` live replenishment risk, batch portfolio refresh + deduplicated SYS-03 alerts (`GET_LOCK` on MySQL, Tier 1 audit), and stateless recommend calculator | Read/Mutate | `DDR-01`–`DDR-03`; `finance_staff` returns `403` |
| `GET / POST /api/v1/intelligence/anomalies*`, `GET / PUT / POST /api/v1/settings/anomalies*` | `M15` anomaly scan, listing, bounded settings | Read/Mutate | Tier 1 audited |

### M16 — Returns, M17 — Finance, M18 — Shipping (`returns.py`, `finance.py`, `shipping.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET / POST /api/v1/returns`, `GET /api/v1/returns/{return_id}`, `GET /api/v1/intelligence/returns/summary` | Customer return intake (`excess_stock` vs `defective`) & summary | Read/Mutate | Over-return capped; Tier 1 audit |
| `GET / POST /api/v1/invoices*`, `/payments`, `/credit-notes`, `/refunds`, `/finance/reconciliation`, `/settings/finance` | Immutable INR invoicing, payments, credit notes, refunds, reconciliation | Read/Mutate | `DELETE` routes return `403`/`405` |
| `GET / POST /api/v1/shipping*`, `PATCH /api/v1/shipping/{id}/status`, `POST .../packing-slip`, `GET .../label` | Pick lists, split shipments (`1:N`), packing slips, labels (`EXCL-02`) | Read/Mutate | Tier 1 audit; `FOR UPDATE` on MySQL |

### SYS-02, SYS-03, SYS-04 (`audit.py`, `alerts.py`, `reports.py`)
| Method & Path | Purpose | Mode | Notes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/history`, `GET /api/v1/history/outbox` | Query immutable `audit_logs` & `audit_outbox` with redacted payloads | Read | Requires `X-NEXORA-Workspace: store_manager` (`403` otherwise); read-only |
| `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{alert_id}/acknowledge`, `/resolve` | List, acknowledge, resolve deduplicated smart alerts | Read/Mutate | Tier 1 audit on ack/resolve |
| `GET /api/v1/reports`, `GET /api/v1/reports/export` | Paginated report preview & formula-safe CSV/JSON export | Read/Audit | Export emits Tier 1 `REPORT_EXPORTED` |

See also: [02 — Module Implementation & Integration Guide](02_MODULE_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md) | [05 — Installation & Configuration Guide](05_INSTALLATION_AND_CONFIGURATION_GUIDE.md).
