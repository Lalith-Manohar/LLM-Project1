"""M03 Customer Management & Cross-Module Integration Workflows A, B, C."""

from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.provenance import RequestProvenance
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog, AuditOutbox
from app.models.inventory import Inventory
from app.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.services.analytics_service import AnalyticsService
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users


def _sqlite_unified_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _do_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    with engine.begin() as conn:
        for ddl in (
            """CREATE TABLE categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(100) NOT NULL UNIQUE, description VARCHAR(255), is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, stock_code VARCHAR(50) NOT NULL UNIQUE, description VARCHAR(255) NOT NULL, category_id INTEGER, base_uom VARCHAR(32) NOT NULL DEFAULT 'unit', allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0, current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00, currency_code CHAR(3) NOT NULL DEFAULT 'INR', lifecycle_stage VARCHAR(32) NOT NULL DEFAULT 'Introduction', is_uci_baseline BOOLEAN NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE uom_conversions (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL, conversion_to_base NUMERIC(12, 6) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT 1, effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, effective_to DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE inventory (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL UNIQUE, current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000, safety_factor NUMERIC(5, 2) NOT NULL DEFAULT 1.20, last_stock_update DATETIME, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE suppliers (id INTEGER PRIMARY KEY AUTOINCREMENT, supplier_name VARCHAR(150) NOT NULL, contact_person VARCHAR(100), email VARCHAR(255), phone VARCHAR(50), address TEXT, lead_time_days INTEGER, is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE supplier_products (id INTEGER PRIMARY KEY AUTOINCREMENT, supplier_id INTEGER NOT NULL, product_id INTEGER NOT NULL, supplier_product_code VARCHAR(64), purchase_price NUMERIC(10, 2) NOT NULL, currency_code CHAR(3) NOT NULL DEFAULT 'INR', lead_time_days INTEGER, minimum_order_quantity NUMERIC(14, 4) NOT NULL DEFAULT 1.0000, uom_code VARCHAR(32) NOT NULL DEFAULT 'unit', is_preferred BOOLEAN NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT 1, effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, effective_to DATETIME, active_supplier_id INTEGER, active_product_id INTEGER, active_preferred_product_id INTEGER, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, uci_customer_ref VARCHAR(64), customer_name VARCHAR(150) NOT NULL, phone VARCHAR(50), email VARCHAR(255), billing_address TEXT NOT NULL, shipping_address TEXT, city VARCHAR(100) NOT NULL, state VARCHAR(100), postal_code VARCHAR(20) NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, order_number VARCHAR(64) NOT NULL UNIQUE, customer_id INTEGER NOT NULL, order_status VARCHAR(24) NOT NULL DEFAULT 'draft', order_demand_type VARCHAR(32) NOT NULL DEFAULT 'recurring_replenishment', requested_delivery_date DATE, is_censored_demand BOOLEAN NOT NULL DEFAULT 0, inventory_deducted BOOLEAN NOT NULL DEFAULT 0, currency_code CHAR(3) NOT NULL DEFAULT 'INR', subtotal NUMERIC(12, 2) NOT NULL DEFAULT 0.00, notes TEXT, confirmed_at DATETIME, cancelled_at DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE order_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL DEFAULT 'unit', quantity NUMERIC(14, 4) NOT NULL, fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000, base_uom_quantity NUMERIC(14, 4) NOT NULL, base_uom_fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, unit_price NUMERIC(10, 2) NOT NULL, line_total NUMERIC(12, 2) NOT NULL)""",
            """CREATE TABLE order_fulfillments (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, fulfillment_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) NOT NULL UNIQUE, fulfillment_status VARCHAR(16) NOT NULL DEFAULT 'completed', notes VARCHAR(255), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), fulfilled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE order_fulfillment_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL, order_item_id INTEGER NOT NULL, quantity_fulfilled NUMERIC(14, 4) NOT NULL, base_uom_quantity_fulfilled NUMERIC(14, 4) NOT NULL)""",
            """CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL, order_id INTEGER, order_fulfillment_id INTEGER, customer_id INTEGER, uci_customer_ref VARCHAR(64), transaction_date DATETIME NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', transaction_type VARCHAR(20) NOT NULL DEFAULT 'standard', source_origin VARCHAR(20) NOT NULL DEFAULT 'operational', currency_code CHAR(3) NOT NULL DEFAULT 'INR', tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00, tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, total_amount NUMERIC(12, 2) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'completed', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE transaction_items (id INTEGER PRIMARY KEY AUTOINCREMENT, transaction_id INTEGER NOT NULL, order_id INTEGER, order_item_id INTEGER, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL DEFAULT 'unit', quantity NUMERIC(14, 4) NOT NULL, base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000, base_uom_quantity NUMERIC(14, 4) NOT NULL, unit_price NUMERIC(10, 2) NOT NULL, line_total NUMERIC(12, 2) NOT NULL)""",
            """CREATE TABLE inventory_movements (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL, movement_type VARCHAR(32) NOT NULL, quantity_delta NUMERIC(14, 4) NOT NULL, previous_quantity NUMERIC(14, 4) NOT NULL, resulting_quantity NUMERIC(14, 4) NOT NULL, reference_type VARCHAR(32) NOT NULL, reference_id INTEGER NOT NULL, reason VARCHAR(255), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE shipments (id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_number VARCHAR(64) NOT NULL UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL, shipping_status VARCHAR(24) NOT NULL DEFAULT 'pending', created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE invoices (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL UNIQUE, customer_id INTEGER NOT NULL, grand_total NUMERIC(12, 2) NOT NULL, amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00)""",
            """CREATE TABLE credit_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, credit_note_number VARCHAR(64) NOT NULL UNIQUE, invoice_id INTEGER NOT NULL, amount NUMERIC(12, 2) NOT NULL)""",
            """CREATE TABLE refunds (id INTEGER PRIMARY KEY AUTOINCREMENT, refund_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) NOT NULL UNIQUE, invoice_id INTEGER NOT NULL, credit_note_id INTEGER NOT NULL, amount NUMERIC(12, 2) NOT NULL, refund_status VARCHAR(32) NOT NULL DEFAULT 'pending')""",
            """CREATE TABLE idempotency_records (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, operation VARCHAR(64) NOT NULL, scope_key BLOB NOT NULL, idempotency_key BLOB NOT NULL, request_hash CHAR(64) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'completed', http_status INTEGER NOT NULL, response_headers JSON, response_body JSON, result_ref VARCHAR(128), response_purged BOOLEAN NOT NULL DEFAULT 0, key_expires_at DATETIME, response_expires_at DATETIME, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(module, operation, scope_key, idempotency_key))""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, idempotency_key VARCHAR(128) NOT NULL UNIQUE, correlation_id VARCHAR(64), payload JSON NOT NULL, retry_count INTEGER NOT NULL DEFAULT 0, max_retries INTEGER NOT NULL DEFAULT 5, next_retry_at DATETIME, status VARCHAR(16) NOT NULL DEFAULT 'pending', last_error VARCHAR(500), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_demo_users(factory)
    return factory


def test_cross_module_workflows_a_b_c():
    SessionLocal = _sqlite_unified_session_factory()

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = LegacyAuthorizedTestClient(app)
    try:
        # Workflow A: Product (M01) -> Supplier (M02) -> Mapping -> Lead-time resolution
        prod = client.post(
            "/api/v1/products",
            json={"stock_code": "WF-SKU-1", "description": "Workflow Widget", "current_unit_price": "100.00"},
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert prod.status_code == 201
        pid = prod.json()["id"]

        with SessionLocal() as s, s.begin():
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            inv.current_quantity = Decimal("20.0000")

        sup = client.post(
            "/api/v1/suppliers",
            json={"supplier_name": "WF Supplier", "lead_time_days": 9},
            headers={"X-NEXORA-Workspace": "Purchase Manager"},
        )
        assert sup.status_code == 201
        sid = sup.json()["id"]

        sp = client.post(
            f"/api/v1/suppliers/{sid}/products",
            json={"product_id": pid, "purchase_price": "60.00", "lead_time_days": 5, "is_preferred": True},
        )
        assert sp.status_code == 201
        lt = client.get(f"/api/v1/suppliers/lead-time/{pid}")
        assert lt.status_code == 200
        assert lt.json()["lead_time_days"] == 5
        assert lt.json()["source"] == "supplier_product"

        # Workflow B: Customer (M03) -> Sale (M04) -> M06 Analytics -> Reversal -> Net 0
        cust = client.post(
            "/api/v1/customers",
            json={
                "customer_name": "WF Customer",
                "billing_address": "MG Road 1",
                "city": "Bengaluru",
                "postal_code": "560001",
            },
            headers={"X-NEXORA-Workspace": "Finance Staff"},
        )
        assert cust.status_code == 201
        cid = cust.json()["id"]
        assert client.get("/api/v1/customers?search=Bengaluru").json()["total"] == 1

        sale = client.post(
            "/api/v1/sales",
            json={"customer_id": cid, "items": [{"product_id": pid, "quantity": "3"}]},
        )
        assert sale.status_code == 201
        sale_id = sale.json()["id"]

        rev_sale = client.post(f"/api/v1/sales/{sale_id}/reverse", json={"reason": "WF B reversal"})
        assert rev_sale.status_code == 200

        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.current_quantity)) == Decimal("20.0000")
            m06 = AnalyticsService(repository=SqlAlchemyAnalyticsRepository(s)).get_summary(
                source_origin="operational",
                provenance=RequestProvenance(selected_workspace="store_manager", action_source="UI", operator_ref=None, correlation_id="wf"),
            )
            assert m06.operational is not None
            assert m06.operational.net_revenue == Decimal("0.00")

        # Workflow C: Order (M05) -> Confirm -> Partial Fulfill -> Reverse -> Audit + M06
        ord_res = client.post(
            "/api/v1/orders",
            json={"customer_id": cid, "items": [{"product_id": pid, "quantity": "5"}]},
        )
        assert ord_res.status_code == 201
        oid = ord_res.json()["id"]
        oi_id = ord_res.json()["items"][0]["id"]
        assert client.post(f"/api/v1/orders/{oid}/confirm").status_code == 200

        ful = client.post(
            f"/api/v1/orders/{oid}/fulfill",
            json={"idempotency_key": "wf-ful-1", "items": [{"order_item_id": oi_id, "quantity_fulfilled": "2"}]},
        )
        assert ful.status_code == 200
        fid = ful.json()["fulfillments"][0]["id"]

        rev_ful = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "wf-rev-1", "reason": "WF C reversal"},
        )
        assert rev_ful.status_code == 200
        assert rev_ful.json()["order_status"] == "confirmed"

        with SessionLocal() as s:
            aud = s.execute(select(AuditLog).where(AuditLog.action == "ORDER_FULFILLMENT_REVERSED")).scalar_one()
            assert aud.entity_id == str(oid)
            assert len(s.execute(select(AuditOutbox)).scalars().all()) >= 3
    finally:
        app.dependency_overrides.clear()
