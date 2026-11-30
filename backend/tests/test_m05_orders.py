"""Focused M05 Order Management & cross-module M06 integration tests."""

from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.provenance import RequestProvenance
from app.db.session import get_db
from app.main import app
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.product import Product
from app.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.services.analytics_service import AnalyticsService


def _sqlite_m05_session_factory() -> sessionmaker[Session]:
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
            """CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, uci_customer_ref VARCHAR(64), customer_name VARCHAR(150) NOT NULL, phone VARCHAR(50), email VARCHAR(255), billing_address TEXT NOT NULL, shipping_address TEXT, city VARCHAR(100) NOT NULL, state VARCHAR(100), postal_code VARCHAR(20) NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, stock_code VARCHAR(50) NOT NULL UNIQUE, description VARCHAR(255) NOT NULL, category_id INTEGER, base_uom VARCHAR(32) NOT NULL DEFAULT 'unit', allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0, current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00, currency_code CHAR(3) NOT NULL DEFAULT 'INR', lifecycle_stage VARCHAR(32) NOT NULL DEFAULT 'Introduction', is_uci_baseline BOOLEAN NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE inventory (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL UNIQUE, current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000, safety_factor NUMERIC(5, 2) NOT NULL DEFAULT 1.20, last_stock_update DATETIME, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE uom_conversions (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL, conversion_to_base NUMERIC(12, 6) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT 1, effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, effective_to DATETIME)""",
            """CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, order_number VARCHAR(64) NOT NULL UNIQUE, customer_id INTEGER NOT NULL, order_status VARCHAR(24) NOT NULL DEFAULT 'draft', order_demand_type VARCHAR(32) NOT NULL DEFAULT 'recurring_replenishment', requested_delivery_date DATE, is_censored_demand BOOLEAN NOT NULL DEFAULT 0, inventory_deducted BOOLEAN NOT NULL DEFAULT 0, currency_code CHAR(3) NOT NULL DEFAULT 'INR', subtotal NUMERIC(12, 2) NOT NULL DEFAULT 0.00, notes TEXT, confirmed_at DATETIME, cancelled_at DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE order_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL DEFAULT 'unit', quantity NUMERIC(14, 4) NOT NULL, fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000, base_uom_quantity NUMERIC(14, 4) NOT NULL, base_uom_fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000, unit_price NUMERIC(10, 2) NOT NULL, line_total NUMERIC(12, 2) NOT NULL)""",
            """CREATE TABLE order_fulfillments (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, fulfillment_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) NOT NULL UNIQUE, fulfillment_status VARCHAR(16) NOT NULL DEFAULT 'completed', notes VARCHAR(255), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), fulfilled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE order_fulfillment_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL, order_item_id INTEGER NOT NULL, quantity_fulfilled NUMERIC(14, 4) NOT NULL, base_uom_quantity_fulfilled NUMERIC(14, 4) NOT NULL)""",
            """CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL, order_id INTEGER, order_fulfillment_id INTEGER, customer_id INTEGER, uci_customer_ref VARCHAR(64), transaction_date DATETIME NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', transaction_type VARCHAR(20) NOT NULL DEFAULT 'standard', source_origin VARCHAR(20) NOT NULL DEFAULT 'operational', currency_code CHAR(3) NOT NULL DEFAULT 'INR', tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00, tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, total_amount NUMERIC(12, 2) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'completed', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE transaction_items (id INTEGER PRIMARY KEY AUTOINCREMENT, transaction_id INTEGER NOT NULL, order_id INTEGER, order_item_id INTEGER, product_id INTEGER NOT NULL, uom_code VARCHAR(32) NOT NULL DEFAULT 'unit', quantity NUMERIC(14, 4) NOT NULL, base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000, base_uom_quantity NUMERIC(14, 4) NOT NULL, unit_price NUMERIC(10, 2) NOT NULL, line_total NUMERIC(12, 2) NOT NULL)""",
            """CREATE TABLE inventory_movements (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL, movement_type VARCHAR(32) NOT NULL, quantity_delta NUMERIC(14, 4) NOT NULL, previous_quantity NUMERIC(14, 4) NOT NULL, resulting_quantity NUMERIC(14, 4) NOT NULL, reference_type VARCHAR(32) NOT NULL, reference_id INTEGER NOT NULL, reason VARCHAR(255), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE idempotency_records (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, operation VARCHAR(64) NOT NULL, scope_key BLOB NOT NULL, idempotency_key BLOB NOT NULL, request_hash CHAR(64) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'completed', http_status INTEGER NOT NULL, response_headers JSON, response_body JSON, result_ref VARCHAR(128), response_purged BOOLEAN NOT NULL DEFAULT 0, key_expires_at DATETIME, response_expires_at DATETIME, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(module, operation, scope_key, idempotency_key))""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_m05_order_lifecycle_partial_fulfill_reversal_cancel_and_m06_visibility():
    SessionLocal = _sqlite_m05_session_factory()
    with SessionLocal() as s, s.begin():
        cust = Customer(customer_name="B2B Buyer", billing_address="Addr", city="BLR", postal_code="560001")
        p = Product(stock_code="ORD-SKU-1", description="Order Widget", current_unit_price=Decimal("50.00"))
        s.add_all([cust, p])
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("10.0000")))
        cid, pid = cust.id, p.id

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    try:
        # 1. Create draft order for 4 units
        cr = client.post(
            "/api/v1/orders",
            json={"customer_id": cid, "order_demand_type": "contract", "items": [{"product_id": pid, "quantity": "4"}]},
        )
        assert cr.status_code == 201
        ord_data = cr.json()
        oid = ord_data["id"]
        oi_id = ord_data["items"][0]["id"]
        assert ord_data["subtotal"] == "200.00"

        # 2. Confirm reserves 4 units
        cf = client.post(f"/api/v1/orders/{oid}/confirm")
        assert cf.status_code == 200
        assert cf.json()["order_status"] == "confirmed"
        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.reserved_quantity)) == Decimal("4.0000")

        # 3. Partial fulfill 2 units (idempotent)
        ful_payload = {"idempotency_key": "ful-k-1", "items": [{"order_item_id": oi_id, "quantity_fulfilled": "2"}]}
        f1 = client.post(f"/api/v1/orders/{oid}/fulfill", json=ful_payload)
        assert f1.status_code == 200
        assert f1.json()["order_status"] == "partially_fulfilled"
        fid = f1.json()["fulfillments"][0]["id"]

        # Replay returns same state without double deduction
        f2 = client.post(f"/api/v1/orders/{oid}/fulfill", json=ful_payload)
        assert f2.status_code == 200
        assert len(f2.json()["fulfillments"]) == 1

        # M06 SqlAlchemyAnalyticsRepository sees realized INR revenue = 100.00
        with SessionLocal() as s:
            m06_svc = AnalyticsService(repository=SqlAlchemyAnalyticsRepository(s))
            m06_sum = m06_svc.get_summary(
                source_origin="operational",
                provenance=RequestProvenance(selected_workspace="store_manager", action_source="UI", operator_ref=None, correlation_id="c1"),
            )
            assert m06_sum.operational is not None
            assert m06_sum.operational.gross_revenue == Decimal("100.00")

        # 4. Reverse fulfillment restores physical & reserved stock together
        rv = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "rev-k-1", "reason": "Wrong batch"},
        )
        assert rv.status_code == 200
        assert rv.json()["order_status"] == "confirmed"
        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.current_quantity)) == Decimal("10.0000")
            assert Decimal(str(inv.reserved_quantity)) == Decimal("4.0000")

        # 5. Cancel confirmed order releases reserved stock back to 0
        cn = client.post(f"/api/v1/orders/{oid}/cancel", json={"reason": "Customer withdrew"})
        assert cn.status_code == 200
        assert cn.json()["order_status"] == "cancelled"
        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.reserved_quantity)) == Decimal("0.0000")
    finally:
        app.dependency_overrides.clear()
