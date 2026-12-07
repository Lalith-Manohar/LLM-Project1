"""Focused M05 Order Management & cross-module M06 integration tests."""

from decimal import Decimal
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.provenance import RequestProvenance
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import OrderFulfillment
from app.models.product import Product
from app.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.schemas.order import OrderReverseFulfillmentRequest
from app.services import order_service
from app.services.analytics_service import AnalyticsService
from app.services.audit_service import audit_service
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users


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
            """CREATE TABLE shipments (id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_number VARCHAR(64) NOT NULL UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL, shipping_status VARCHAR(24) NOT NULL DEFAULT 'pending', tracking_number VARCHAR(100), carrier_name VARCHAR(100), shipped_at DATETIME, delivered_at DATETIME, cancelled_at DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE invoices (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL UNIQUE, customer_id INTEGER NOT NULL, invoice_date DATE NOT NULL, due_date DATE, currency_code CHAR(3) NOT NULL DEFAULT 'INR', subtotal NUMERIC(12, 2) NOT NULL, tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, grand_total NUMERIC(12, 2) NOT NULL, amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00, payment_status VARCHAR(24) NOT NULL DEFAULT 'unpaid', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE credit_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, credit_note_number VARCHAR(64) NOT NULL UNIQUE, invoice_id INTEGER NOT NULL, return_id INTEGER, amount NUMERIC(12, 2) NOT NULL, reason VARCHAR(255) NOT NULL, issued_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE refunds (id INTEGER PRIMARY KEY AUTOINCREMENT, refund_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) NOT NULL UNIQUE, payout_batch_ref VARCHAR(64), invoice_id INTEGER NOT NULL, credit_note_id INTEGER NOT NULL, amount NUMERIC(12, 2) NOT NULL, payment_method VARCHAR(32) NOT NULL DEFAULT 'bank_transfer', refund_reference VARCHAR(100), refund_status VARCHAR(32) NOT NULL DEFAULT 'pending', notes VARCHAR(255), refunded_at DATETIME, cancelled_at DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_demo_users(factory)
    return factory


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
    client = LegacyAuthorizedTestClient(app)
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
            m06_svc = AnalyticsService(repository=SqlAlchemyAnalyticsRepository(s))
            m06_after = m06_svc.get_summary(
                source_origin="operational",
                provenance=RequestProvenance(selected_workspace="store_manager", action_source="UI", operator_ref=None, correlation_id="c2"),
            )
            assert m06_after.operational is not None
            assert m06_after.operational.gross_revenue == Decimal("100.00")
            assert m06_after.operational.return_amount == Decimal("100.00")
            assert m06_after.operational.net_revenue == Decimal("0.00")

        # 5. Cancel confirmed order releases reserved stock back to 0
        cn = client.post(f"/api/v1/orders/{oid}/cancel", json={"reason": "Customer withdrew"})
        assert cn.status_code == 200
        assert cn.json()["order_status"] == "cancelled"
        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.reserved_quantity)) == Decimal("0.0000")
    finally:
        app.dependency_overrides.clear()


def test_m05_reverse_fulfillment_section_6_2b_guards():
    SessionLocal = _sqlite_m05_session_factory()
    with SessionLocal() as s, s.begin():
        cust = Customer(customer_name="Guard Co", billing_address="Addr", city="BLR", postal_code="560001")
        p = Product(stock_code="GRD-SKU-1", description="Guard Widget", current_unit_price=Decimal("50.00"))
        s.add_all([cust, p])
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("10.0000")))
        cid, pid = cust.id, p.id

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = LegacyAuthorizedTestClient(app)
    try:
        ord_data = client.post(
            "/api/v1/orders",
            json={"customer_id": cid, "items": [{"product_id": pid, "quantity": "2"}]},
        ).json()
        oid = ord_data["id"]
        oi_id = ord_data["items"][0]["id"]
        assert client.post(f"/api/v1/orders/{oid}/confirm").status_code == 200
        ful = client.post(
            f"/api/v1/orders/{oid}/fulfill",
            json={"idempotency_key": "grd-ful-1", "items": [{"order_item_id": oi_id, "quantity_fulfilled": "2"}]},
        ).json()
        fid = ful["fulfillments"][0]["id"]

        # 1. Non-cancelled shipment blocks reversal (409)
        with SessionLocal() as s, s.begin():
            s.execute(
                text("INSERT INTO shipments (shipment_number, order_id, order_fulfillment_id, shipping_status) VALUES ('SHP-1', :oid, :fid, 'pending')"),
                {"oid": oid, "fid": fid},
            )
        blk_shp = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-1", "reason": "Blocked by shipment"},
        )
        assert blk_shp.status_code == 409

        # Cancel shipment, add paid invoice without credit note -> blocked (409)
        with SessionLocal() as s, s.begin():
            s.execute(text("UPDATE shipments SET shipping_status='cancelled', cancelled_at=CURRENT_TIMESTAMP WHERE order_fulfillment_id=:fid"), {"fid": fid})
            s.execute(
                text("INSERT INTO invoices (invoice_number, order_id, order_fulfillment_id, customer_id, invoice_date, subtotal, grand_total, amount_paid, payment_status) VALUES ('INV-G1', :oid, :fid, :cid, '2026-01-01', 100.00, 100.00, 100.00, 'paid')"),
                {"oid": oid, "fid": fid, "cid": cid},
            )
        blk_inv = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-2", "reason": "Blocked by invoice"},
        )
        assert blk_inv.status_code == 409

        # Add full credit note, still open refund payable (amount_paid=100, refunded=0) -> blocked (409)
        with SessionLocal() as s, s.begin():
            inv_id = s.execute(text("SELECT id FROM invoices WHERE order_fulfillment_id=:fid"), {"fid": fid}).scalar_one()
            s.execute(
                text("INSERT INTO credit_notes (credit_note_number, invoice_id, amount, reason) VALUES ('CN-1', :inv_id, 100.00, 'Full credit')"),
                {"inv_id": inv_id},
            )
        blk_ref = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-3", "reason": "Blocked by open refund"},
        )
        assert blk_ref.status_code == 409

        # Complete refund -> reversal succeeds (200), idempotent replay works, new key -> 409
        with SessionLocal() as s, s.begin():
            inv_id = s.execute(text("SELECT id FROM invoices WHERE order_fulfillment_id=:fid"), {"fid": fid}).scalar_one()
            cn_id = s.execute(text("SELECT id FROM credit_notes WHERE invoice_id=:inv_id"), {"inv_id": inv_id}).scalar_one()
            s.execute(
                text("INSERT INTO refunds (refund_number, idempotency_key, invoice_id, credit_note_id, amount, refund_status, refunded_at) VALUES ('REF-1', 'ref-k-1', :inv_id, :cn_id, 100.00, 'completed', CURRENT_TIMESTAMP)"),
                {"inv_id": inv_id, "cn_id": cn_id},
            )
        ok_rev = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-4", "reason": "All guards cleared"},
        )
        assert ok_rev.status_code == 200
        assert ok_rev.json()["order_status"] == "confirmed"

        with SessionLocal() as s:
            rev_mvs = s.execute(
                select(InventoryMovement)
                .where(
                    InventoryMovement.movement_type == "fulfillment_reversal",
                    InventoryMovement.reference_id == fid,
                )
                .order_by(InventoryMovement.id.asc())
            ).scalars().all()
            assert len(rev_mvs) == 1
            aud = s.execute(
                select(AuditLog).where(AuditLog.action == "ORDER_FULFILLMENT_REVERSED")
            ).scalar_one()
            assert aud.module == "M05_ORDERS"
            assert aud.entity_id == str(oid)
            assert aud.after_values == {
                "reversed_fulfillment_id": fid,
                "movement_ids": [rev_mvs[0].id],
                "order_status": "confirmed",
            }

        replay = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-4", "reason": "All guards cleared"},
        )
        assert replay.status_code == 200
        dup_new_key = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{fid}/reverse",
            json={"idempotency_key": "grd-rev-5", "reason": "Already reversed"},
        )
        assert dup_new_key.status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_m05_reverse_fulfillment_rolls_back_when_tier1_audit_fails(monkeypatch):
    SessionLocal = _sqlite_m05_session_factory()
    with SessionLocal() as s, s.begin():
        cust = Customer(customer_name="Rollback Co", billing_address="Addr", city="BLR", postal_code="560001")
        p = Product(stock_code="RB-SKU-1", description="Rollback Widget", current_unit_price=Decimal("50.00"))
        s.add_all([cust, p])
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("10.0000")))
        cid, pid = cust.id, p.id

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = LegacyAuthorizedTestClient(app)
    try:
        ord_data = client.post(
            "/api/v1/orders",
            json={"customer_id": cid, "items": [{"product_id": pid, "quantity": "2"}]},
        ).json()
        oid = ord_data["id"]
        oi_id = ord_data["items"][0]["id"]
        assert client.post(f"/api/v1/orders/{oid}/confirm").status_code == 200
        ful = client.post(
            f"/api/v1/orders/{oid}/fulfill",
            json={"idempotency_key": "rb-ful-1", "items": [{"order_item_id": oi_id, "quantity_fulfilled": "2"}]},
        ).json()
        fid = ful["fulfillments"][0]["id"]

        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        monkeypatch.setattr(audit_service, "record_tier1_event", _boom)
        with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
            with SessionLocal() as s, s.begin():
                order_service.reverse_fulfillment(
                    s,
                    oid,
                    fid,
                    OrderReverseFulfillmentRequest(idempotency_key="rb-rev-1", reason="Should roll back"),
                )

        with SessionLocal() as s:
            ful_row = s.execute(select(OrderFulfillment).where(OrderFulfillment.id == fid)).scalar_one()
            assert ful_row.fulfillment_status == "completed"
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.current_quantity)) == Decimal("8.0000")
            assert Decimal(str(inv.reserved_quantity)) == Decimal("0.0000")
            rev_mvs = s.execute(
                select(InventoryMovement).where(InventoryMovement.movement_type == "fulfillment_reversal")
            ).scalars().all()
            assert rev_mvs == []
    finally:
        app.dependency_overrides.clear()
