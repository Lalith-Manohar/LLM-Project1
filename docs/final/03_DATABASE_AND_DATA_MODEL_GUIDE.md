# 03 — Database and Data Model Guide

## 1. Relational Schema Overview
NEXORA targets **MySQL 8.x (`InnoDB`, `utf8mb4_unicode_ci`)** managed through **SQLAlchemy 2.x** ORM models (`backend/app/models/`) and **Alembic** migrations `0001`–`0007` (`backend/alembic/versions/`).

```mermaid
erDiagram
    categories ||--o{ products : "categorizes"
    products ||--|| inventory : "holds stock"
    products ||--o{ uom_conversions : "converts UoM"
    products ||--o{ inventory_movements : "records physical delta"
    suppliers ||--o{ supplier_products : "supplies"
    products ||--o{ supplier_products : "sourced via"
    customers ||--o{ orders : "places"
    orders ||--o{ order_items : "contains"
    orders ||--o{ order_fulfillments : "fulfilled by"
    order_fulfillments ||--o{ transactions : "realizes sale"
    transactions ||--o{ transaction_items : "line items"
    suppliers ||--o{ purchase_orders : "receives PO"
    purchase_orders ||--o{ purchase_order_items : "orders"
    purchase_orders ||--o{ purchase_order_receipts : "receives goods"
    orders ||--o{ invoices : "billed by"
    invoices ||--o{ payments : "paid by"
    invoices ||--o{ credit_notes : "credited by"
    credit_notes ||--o{ refunds : "refunded via"
    orders ||--o{ shipments : "shipped via"
    products ||--o{ product_lifecycle_snapshots : "lifecycle history"
    products ||--o| product_lifecycle_state : "hysteresis state"
    model_runs ||--o{ forecasts : "generates"
    products ||--o{ forecasts : "forecasted for"
```

## 2. Core Entities, Keys, and Constraints
- **Catalog & Inventory (`M01`, `M09`, `M10`):**
  - `categories` (`uq_categories_name`), `products` (`uq_products_stock_code`, `chk_products_price_nonneg`, `is_uci_baseline`), `uom_conversions` (half-open `[effective_from, effective_to)` rollover with `uq_uom_one_active` via MySQL generated columns).
  - `inventory` (`1:1` with `products`, `current_quantity`, `reserved_quantity`, `minimum_stock`, `safety_factor`, `version` optimistic lock).
  - `inventory_movements` (append-only physical delta ledger; never updated/deleted).
- **Parties & Procurement (`M02`, `M03`, `M11`):**
  - `suppliers`, `supplier_products` (`lead_time_days`, `purchase_price`, `minimum_order_quantity`).
  - `customers` (`is_active`, `uci_customer_ref`, default `country='India'`).
  - `purchase_orders`, `purchase_order_items`, `purchase_order_receipts` (`idempotency_key` unique guard; only `approved` and `partially_received` contribute Incoming Stock).
- **Orders, Sales, Returns, Finance & Shipping (`M04`, `M05`, `M16`, `M17`, `M18`):**
  - `orders`, `order_items`, `order_fulfillments`, `transactions`, `transaction_items`.
  - `customer_returns`, `return_items` (`excess_stock` vs `defective`/`damaged` disposition; over-return capped against fulfilled/sold qty).
  - `invoices` (immutable INR snapshots), `payments` (idempotent), `credit_notes`, `refunds` (over-refund capped).
  - `shipments`, `shipment_items`, `shipment_events` (`1:N` split shipments against confirmed/fulfilled order quantities).
- **Intelligence & Governance (`M08`, `M12`, `M15`, `SYS-02`, `SYS-03`):**
  - `product_lifecycle_snapshots` (`chk_pls_no_auto_discontinued` prevents `scheduled_evaluation` from assigning `Discontinued`) and `product_lifecycle_state` (hysteresis counter + `version`).
  - `model_runs`, `forecasts`, `daily_demand_observations` (`demand_date`, `granularity`, `source_origin`, `recurring_base_uom_qty`, `non_recurring_bulk_qty`, `adjusted_net_base_uom_qty`, `order_count`, `is_censored_demand`), `demand_quarantine`, `demand_adjustments`.
  - `anomaly_events`, `alerts`, `operational_settings` (`min_bound`/`max_bound`), `idempotency_records`.
  - `audit_logs` (`uq_audit_idempotency`, append-only) and `audit_outbox` (`uq_outbox_idempotency`, `chk_outbox_retry`).

## 3. Alembic Migration History (`0001`–`0007`)
Located in `backend/alembic/versions/`:
1. `0001_stage1_foundation.py` — Foundation tables (`categories`, `products`, `uom_conversions`, `inventory`, `idempotency_records`, `audit_logs`, `audit_outbox`).
2. `0002_shared_config_and_parties.py` — `operational_settings`, `suppliers`, `supplier_products`, `customers`.
3. `0003_orders_and_movements.py` — `orders`, `order_items`, `order_fulfillments`, `inventory_movements`.
4. `0004_sales_and_procurement.py` — `transactions`, `transaction_items`, `purchase_orders`, `purchase_order_items`, `purchase_order_receipts`.
5. `0005_intelligence_and_alerts.py` — `model_runs`, `forecasts`, `daily_demand_observations`, `demand_quarantine`, `demand_adjustments`, `product_lifecycle_snapshots`, `product_lifecycle_state`, `anomaly_events`, `alerts`.
6. `0006_finance_and_returns.py` — `customer_returns`, `return_items`, `invoices`, `payments`, `credit_notes`, `refunds`.
7. `0007_shipping.py` — `shipments`, `shipment_items`, `shipment_events`.

## 4. Transaction & Concurrency Patterns
- **Caller-Owned Transactions:** Services and repositories (`SqlAlchemyLifecycleRepository`, `AuditService`, `OrderFulfillmentService`, `FinanceService`, `ReturnService`, `ShippingService`) participate in caller-owned SQLAlchemy transactions and flush without silently committing.
- **Tier 1 Fail-Closed Audit (`DDR-10`):** Critical mutations call `audit_service.record_tier1_event(session, ...)` inside the same transaction; any audit failure rolls back the entire business operation.
- **MySQL Concurrency Primitives:** `SELECT ... FOR UPDATE` (`M01` UoM rollover, `M18` shipments), `FOR UPDATE SKIP LOCKED` (`OutboxWorker`), and `GET_LOCK` (`M12` retraining, Stage B4 UCI import) are implemented for MySQL 8 and bypassed/no-oped on SQLite test engines.

## 5. Seed Scripts & Demo-Data Boundaries
Located in `backend/app/seeds/`:
- **Stage B1 (`catalog_seed.py`, `parties_seed.py`, `opening_inventory_seed.py`):** Seeds `4` showcase categories, `12` showcase UCI SKUs with INR unit prices and UoM conversions, suppliers/customers, and audited opening inventory balances.
- **Stage B2 (`orders_sales_seed.py`, `procurement_seed.py`, `operations_seed.py`):** Seeds idempotent operational orders, sales, POs, returns, invoices, payments, and shipments.
- **Stage B3 (`forecast_seed.py`, `lifecycle_seed.py`, `planner_validation_seed.py`, `intelligence_seed.py`):** Persists showcase forecasts (`commit=False` inside seed transaction), evaluates M08 lifecycle snapshots, and validates M14 planner math non-mutatingly.
- **Stage B4 (`uci_historical_sales_seed.py`):** Resumable, batch-audited (`TIER_2_OUTBOX_RESILIENT`) importer for `online_retail_II.csv` (`source_origin='uci_historical'`, `GBP`), strictly isolated from operational inventory/INR ledgers.

## 6. UCI Dataset, PIT Integrity, and M08 Date Semantics
- **UCI Online Retail II (`backend/ml/data/raw/online_retail_II.csv`):** Historical 2009–2011 transactions separated into 4 streams (`gross_sales`, `cancellation`, `return_credit`, `exceptional`). Processed daily demand lives in `daily_product_demand.csv`.
- **PIT Price History (`backend/ml/data/processed/pit_sku_price_history.json`):** Immutable Point-in-Time price lookup used by experimental Task 12 services; SHA-256 verified unchanged (`86BE009703CF0F31354953F69FEEC28BDE5A4B8F76A6041DCCC517B309489B1F`).
- **M08 Date Semantics (Explicit Distinction):**
  - `catalog_created_date` (`Product.created_at.date()`): Database row creation timestamp (e.g., 2026 when seeded).
  - `onboarded_date`: Dedicated product onboarding/launch date; **no column exists on `products`** (`None` in SQLAlchemy unless explicitly supplied).
  - `first_observed_sales_date`: Earliest causal positive sale date `<= anchor_date` (`2011-12-09` for `uci_historical`).
  - `LifecycleService._resolve_sku_age_anchor` never fabricates an onboarding date and never uses 2026 `Product.created_at` to trap 2009–2011 UCI SKUs in `Introduction`.

See also: [02 — Module Implementation & Integration Guide](02_MODULE_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md) | [04 — API Reference](04_API_REFERENCE.md).
