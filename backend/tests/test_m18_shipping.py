"""Comprehensive M18 Shipping & Delivery backend tests (DDR-05, EXCL-02, Tier 1 audit)."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import require_destructive_mysql_test_url
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.finance import Invoice
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.shipping import PackingSlip, Shipment, ShipmentEvent, ShipmentItem
from app.services.audit_service import audit_service


def _sqlite_m18_session_factory() -> sessionmaker[Session]:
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
            """CREATE TABLE invoices (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER NOT NULL UNIQUE, customer_id INTEGER NOT NULL, invoice_date DATE NOT NULL, due_date DATE, currency_code CHAR(3) NOT NULL DEFAULT 'INR', subtotal NUMERIC(12, 2) NOT NULL, tax_rate NUMERIC(5, 2), tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, grand_total NUMERIC(12, 2) NOT NULL, amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00, payment_status VARCHAR(24) NOT NULL DEFAULT 'unpaid', billing_snapshot JSON NOT NULL DEFAULT '{}', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE credit_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, credit_note_number VARCHAR(64) NOT NULL UNIQUE, invoice_id INTEGER NOT NULL, return_id INTEGER, amount NUMERIC(12, 2) NOT NULL, reason VARCHAR(255) NOT NULL, issued_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE refunds (id INTEGER PRIMARY KEY AUTOINCREMENT, refund_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128) NOT NULL UNIQUE, payout_batch_ref VARCHAR(64), invoice_id INTEGER NOT NULL, credit_note_id INTEGER NOT NULL, amount NUMERIC(12, 2) NOT NULL, payment_method VARCHAR(32) NOT NULL DEFAULT 'bank_transfer', refund_reference VARCHAR(100), refund_status VARCHAR(32) NOT NULL DEFAULT 'pending', notes VARCHAR(255), refunded_at DATETIME, cancelled_at DATETIME, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE shipments (id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_number VARCHAR(64) NOT NULL UNIQUE, order_id INTEGER NOT NULL, order_fulfillment_id INTEGER, invoice_id INTEGER, shipping_address TEXT NOT NULL, delivery_method VARCHAR(50) NOT NULL DEFAULT 'Standard Delivery', shipping_status VARCHAR(24) NOT NULL DEFAULT 'pending', internal_tracking_ref VARCHAR(100), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE shipment_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, shipment_id INTEGER NOT NULL, order_item_id INTEGER NOT NULL, order_fulfillment_id INTEGER, order_fulfillment_item_id INTEGER, quantity NUMERIC(14, 4) NOT NULL, base_uom_quantity NUMERIC(14, 4) NOT NULL, UNIQUE(shipment_id, order_item_id))""",
            """CREATE TABLE packing_slips (id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_id INTEGER NOT NULL, slip_number VARCHAR(64) NOT NULL UNIQUE, revision_no INTEGER NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), generated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(shipment_id, revision_no))""",
            """CREATE TABLE shipment_events (id INTEGER PRIMARY KEY AUTOINCREMENT, shipment_id INTEGER NOT NULL, status VARCHAR(24) NOT NULL, notes VARCHAR(255), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), event_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE demo_users (id INTEGER PRIMARY KEY AUTOINCREMENT, user_key VARCHAR(64) NOT NULL UNIQUE, display_name VARCHAR(120) NOT NULL, access_level VARCHAR(32) NOT NULL, assigned_workspace VARCHAR(32) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT 1, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _setup_client_and_order(
    SessionLocal: sessionmaker[Session],
    *,
    shipping_address: str | None = "Dock 4, Tech Park",
    billing_address: str = "12 MG Road",
    city: str = "Bengaluru",
    state: str | None = "Karnataka",
    postal_code: str = "560001",
    country: str = "India",
    fulfill_qty: str = "6",
    order_qty: str = "10",
):
    with SessionLocal() as s, s.begin():
        cust = Customer(
            customer_name="Acme Retail",
            billing_address=billing_address,
            shipping_address=shipping_address,
            city=city,
            state=state,
            postal_code=postal_code,
            country=country,
        )
        prod = Product(
            stock_code=f"SHP-{uuid.uuid4().hex[:6].upper()}",
            description="Shipping Test Widget",
            current_unit_price=Decimal("100.00"),
        )
        s.add_all([cust, prod])
        s.flush()
        s.add(Inventory(product_id=prod.id, current_quantity=Decimal("50.0000")))
        for ukey, uname, uws in (
            ("demo_store_manager", "Store Manager (Admin)", "store_manager"),
            ("demo_inventory_staff", "Inventory Staff", "inventory_staff"),
            ("demo_purchase_manager", "Purchase Manager", "purchase_manager"),
            ("demo_finance_staff", "Finance Staff", "finance_staff"),
        ):
            s.execute(
                text(
                    "INSERT OR IGNORE INTO demo_users (user_key, display_name, access_level, assigned_workspace, is_active) "
                    "VALUES (:k, :n, :w, :w, 1)"
                ),
                {"k": ukey, "n": uname, "w": uws},
            )
        cid, pid = cust.id, prod.id

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(
        app,
        headers={
            "X-NEXORA-Workspace": "store_manager",
            "X-NEXORA-Demo-User": "demo_store_manager",
        },
    )

    cr = client.post(
        "/api/v1/orders",
        json={"customer_id": cid, "items": [{"product_id": pid, "quantity": order_qty}]},
    )
    assert cr.status_code == 201
    oid = cr.json()["id"]
    oi_id = cr.json()["items"][0]["id"]
    assert client.post(f"/api/v1/orders/{oid}/confirm").status_code == 200
    ful = client.post(
        f"/api/v1/orders/{oid}/fulfill",
        json={"idempotency_key": f"ful-{uuid.uuid4().hex[:8]}", "items": [{"order_item_id": oi_id, "quantity_fulfilled": fulfill_qty}]},
    )
    assert ful.status_code == 200
    ful_id = ful.json()["fulfillments"][0]["id"]
    return client, cid, pid, oid, oi_id, ful_id


def test_m18_openapi_router_mounted():
    paths = app.openapi()["paths"]
    assert "/api/v1/shipping" in paths
    assert "/api/v1/shipping/orders" in paths
    assert "/api/v1/shipping/pick-lists" in paths
    assert "/api/v1/shipping/{shipment_id}" in paths
    assert "/api/v1/shipping/{shipment_id}/packing-slip" in paths
    assert "/api/v1/shipping/{shipment_id}/label" in paths
    assert "/api/v1/shipping/{shipment_id}/status" in paths


def test_m18_split_shipments_picklist_slips_labels_lifecycle_and_m05_guard():
    SessionLocal = _sqlite_m18_session_factory()
    client, cid, pid, oid, oi_id, ful_id = _setup_client_and_order(SessionLocal)
    try:
        # 1. Shipping orders queue
        q = client.get("/api/v1/shipping/orders")
        assert q.status_code == 200
        assert q.json()["total"] == 1
        assert q.json()["items"][0]["items"][0]["remaining_to_ship"] == "6.0000"

        # 2. Create first split shipment (2 of 6 fulfilled), no invoice
        s1 = client.post(
            "/api/v1/shipping",
            json={
                "order_id": oid,
                "order_fulfillment_id": ful_id,
                "delivery_method": "Express Van",
                "items": [{"order_item_id": oi_id, "quantity": "2"}],
            },
            headers={
                "X-NEXORA-Workspace": "Inventory Staff",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        assert s1.status_code == 201
        s1_data = s1.json()
        s1_id = s1_data["id"]
        assert s1_data["shipping_status"] == "pending"
        assert s1_data["shipping_address"] == "Dock 4, Tech Park"
        assert s1_data["invoice_id"] is None
        assert len(s1_data["events"]) == 1

        # 3. Inventory & fulfilled_quantity untouched by shipping
        with SessionLocal() as s:
            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.current_quantity)) == Decimal("44.0000")
            oi = s.execute(select(OrderItem).where(OrderItem.id == oi_id)).scalar_one()
            assert Decimal(str(oi.fulfilled_quantity)) == Decimal("6.0000")

        # 4. Create second split shipment (3 of 6) with same-order invoice
        with SessionLocal() as s, s.begin():
            inv_row = Invoice(
                invoice_number="INV-TEST-1",
                order_id=oid,
                order_fulfillment_id=ful_id,
                customer_id=cid,
                invoice_date=date.today(),
                subtotal=Decimal("600.00"),
                tax_rate=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                grand_total=Decimal("600.00"),
                billing_snapshot={},
            )
            s.add(inv_row)
            s.flush()
            inv_id = inv_row.id

        s2 = client.post(
            "/api/v1/shipping",
            json={
                "order_id": oid,
                "invoice_id": inv_id,
                "items": [{"order_item_id": oi_id, "quantity": "3"}],
            },
        )
        assert s2.status_code == 201
        s2_id = s2.json()["id"]
        assert s2.json()["invoice_id"] == inv_id

        # 5. Over-shipment rejection (cumulative 5 + 2 = 7 > 6) -> 422
        over = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "2"}]},
        )
        assert over.status_code == 422

        # 6. Pick list aggregates both pending shipments (2 + 3 = 5)
        pl = client.get("/api/v1/shipping/pick-lists")
        assert pl.status_code == 200
        assert pl.json()["pending_shipment_count"] == 2
        assert Decimal(pl.json()["items"][0]["total_quantity_to_pick"]) == Decimal("5.0000")

        # 7. Cancel s2 pre-dispatch -> releases 3 units back to shippable pool
        c2 = client.patch(
            f"/api/v1/shipping/{s2_id}/status",
            json={"shipping_status": "cancelled", "notes": "Repack needed"},
        )
        assert c2.status_code == 200
        assert c2.json()["shipping_status"] == "cancelled"

        # Cannot move cancelled shipment forward -> 409
        bad_resume = client.patch(
            f"/api/v1/shipping/{s2_id}/status",
            json={"shipping_status": "packed"},
        )
        assert bad_resume.status_code == 409

        # Now 4 units can be shipped (2 active + 4 = 6)
        s3 = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "4"}]},
        )
        assert s3.status_code == 201

        # 8. Packing slip generation & revision history
        ps1 = client.post(f"/api/v1/shipping/{s1_id}/packing-slip")
        assert ps1.status_code == 201
        assert ps1.json()["revision_no"] == 1
        ps2 = client.post(f"/api/v1/shipping/{s1_id}/packing-slip")
        assert ps2.status_code == 201
        assert ps2.json()["revision_no"] == 2
        assert ps2.json()["slip_number"] != ps1.json()["slip_number"]

        # 9. Customer address edit does NOT mutate frozen shipment snapshot
        with SessionLocal() as s, s.begin():
            c_row = s.execute(select(Customer).where(Customer.id == cid)).scalar_one()
            c_row.shipping_address = "New Warehouse 99"
        lbl = client.get(f"/api/v1/shipping/{s1_id}/label")
        assert lbl.status_code == 200
        assert lbl.json()["shipping_address"] == "Dock 4, Tech Park"
        assert lbl.json()["delivery_method"] == "Express Van"

        # 10. Status progression: pending -> packed -> dispatched -> delivered
        assert client.patch(f"/api/v1/shipping/{s1_id}/status", json={"shipping_status": "packed"}).status_code == 200
        # Invalid backward transition packed -> pending -> 409
        assert client.patch(f"/api/v1/shipping/{s1_id}/status", json={"shipping_status": "pending"}).status_code == 409

        disp = client.patch(
            f"/api/v1/shipping/{s1_id}/status",
            json={"shipping_status": "dispatched", "internal_tracking_ref": "TRK-INT-001"},
        )
        assert disp.status_code == 200
        assert disp.json()["internal_tracking_ref"] == "TRK-INT-001"

        # Cannot cancel after dispatch -> 409
        assert client.patch(f"/api/v1/shipping/{s1_id}/status", json={"shipping_status": "cancelled"}).status_code == 409

        deliv = client.patch(
            f"/api/v1/shipping/{s1_id}/status",
            json={"shipping_status": "delivered", "notes": "Signed by receiver"},
        )
        assert deliv.status_code == 200
        assert deliv.json()["shipping_status"] == "delivered"
        assert [e["status"] for e in deliv.json()["events"]] == ["pending", "packed", "dispatched", "delivered"]

        # 11. M05 fulfilment reversal remains blocked by active shipment
        rev = client.post(
            f"/api/v1/orders/{oid}/fulfillments/{ful_id}/reverse",
            json={"idempotency_key": f"rev-{uuid.uuid4().hex[:8]}", "reason": "Attempt reverse"},
        )
        assert rev.status_code == 409

        # 12. Tier 1 audit logs written
        with SessionLocal() as s:
            logs = s.execute(select(AuditLog).where(AuditLog.module == "M18_SHIPPING")).scalars().all()
            assert len(logs) >= 6
    finally:
        app.dependency_overrides.clear()


def test_m18_address_fallback_unusable_address_and_cross_order_invoice_rejection():
    SessionLocal = _sqlite_m18_session_factory()
    # Billing fallback when shipping_address is None
    client, cid, pid, oid, oi_id, ful_id = _setup_client_and_order(
        SessionLocal, shipping_address=None, state=None
    )
    try:
        res = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "1"}]},
        )
        assert res.status_code == 201
        assert res.json()["shipping_address"] == "12 MG Road, Bengaluru, 560001, India"

        # Invoice belonging to another order -> 409
        with SessionLocal() as s, s.begin():
            other_ord = Order(order_number="ORD-OTHER", customer_id=cid, order_status="fulfilled", inventory_deducted=True)
            s.add(other_ord)
            s.flush()
            other_inv = Invoice(
                invoice_number="INV-OTHER",
                order_id=other_ord.id,
                order_fulfillment_id=999,
                customer_id=cid,
                invoice_date=date.today(),
                subtotal=Decimal("10.00"),
                tax_rate=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                grand_total=Decimal("10.00"),
                billing_snapshot={},
            )
            s.add(other_inv)
            s.flush()
            other_inv_id = other_inv.id

        bad_inv = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "invoice_id": other_inv_id, "items": [{"order_item_id": oi_id, "quantity": "1"}]},
        )
        assert bad_inv.status_code == 409

        # Unusable destination address -> 422
        with SessionLocal() as s, s.begin():
            c_row = s.execute(select(Customer).where(Customer.id == cid)).scalar_one()
            c_row.billing_address = "   "
            c_row.shipping_address = None
        no_addr = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "1"}]},
        )
        assert no_addr.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_m18_tier1_audit_failure_rolls_back_shipment(monkeypatch):
    SessionLocal = _sqlite_m18_session_factory()
    client, _cid, _pid, oid, oi_id, _ful_id = _setup_client_and_order(SessionLocal)
    try:
        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        monkeypatch.setattr(audit_service, "record_tier1_event", _boom)
        with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
            client.post(
                "/api/v1/shipping",
                json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "1"}]},
            )
        with SessionLocal() as s:
            assert s.execute(select(Shipment)).scalars().all() == []
            assert s.execute(select(ShipmentItem)).scalars().all() == []
            assert s.execute(select(ShipmentEvent)).scalars().all() == []
    finally:
        app.dependency_overrides.clear()


def test_m18_eligibility_inactive_customer_filtering_ofi_bounds_and_terminal_states():
    SessionLocal = _sqlite_m18_session_factory()
    client, cid, pid, oid, oi_id, ful_id = _setup_client_and_order(SessionLocal)
    try:
        # Draft / confirmed orders cannot be shipped -> 409
        dr = client.post(
            "/api/v1/orders",
            json={"customer_id": cid, "items": [{"product_id": pid, "quantity": "2"}]},
        )
        assert dr.status_code == 201
        draft_oid = dr.json()["id"]
        draft_oi = dr.json()["items"][0]["id"]
        assert (
            client.post(
                "/api/v1/shipping",
                json={"order_id": draft_oid, "items": [{"order_item_id": draft_oi, "quantity": "1"}]},
            ).status_code
            == 409
        )
        assert client.post(f"/api/v1/orders/{draft_oid}/confirm").status_code == 200
        assert (
            client.post(
                "/api/v1/shipping",
                json={"order_id": draft_oid, "items": [{"order_item_id": draft_oi, "quantity": "1"}]},
            ).status_code
            == 409
        )

        # Duplicate order_item_id in same shipment -> 422
        assert (
            client.post(
                "/api/v1/shipping",
                json={
                    "order_id": oid,
                    "items": [
                        {"order_item_id": oi_id, "quantity": "1"},
                        {"order_item_id": oi_id, "quantity": "1"},
                    ],
                },
            ).status_code
            == 422
        )

        # Unknown order_item_id / unknown shipment_id -> 404
        assert (
            client.post(
                "/api/v1/shipping",
                json={"order_id": oid, "items": [{"order_item_id": 99999, "quantity": "1"}]},
            ).status_code
            == 404
        )
        assert client.get("/api/v1/shipping/99999").status_code == 404

        # Deactivate customer -> existing fulfilled order remains shippable (201)
        with SessionLocal() as s, s.begin():
            c_row = s.execute(select(Customer).where(Customer.id == cid)).scalar_one()
            c_row.is_active = False

        # Link to order_fulfillment_item_id and enforce cumulative OFI bound
        with SessionLocal() as s:
            ofi_id = s.execute(
                text("SELECT id FROM order_fulfillment_items WHERE order_fulfillment_id = :fid"),
                {"fid": ful_id},
            ).scalar_one()

        s_ofi = client.post(
            "/api/v1/shipping",
            json={
                "order_id": oid,
                "order_fulfillment_id": ful_id,
                "items": [{"order_item_id": oi_id, "order_fulfillment_item_id": ofi_id, "quantity": "4"}],
            },
        )
        assert s_ofi.status_code == 201
        sid = s_ofi.json()["id"]

        # List & filter shipments + get detail
        lst = client.get(f"/api/v1/shipping?order_id={oid}&shipping_status=pending&page=1&page_size=10")
        assert lst.status_code == 200
        assert lst.json()["total"] == 1
        det = client.get(f"/api/v1/shipping/{sid}")
        assert det.status_code == 200
        assert det.json()["id"] == sid

        # Progress to delivered and verify terminal immutability
        assert client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "packed"}).status_code == 200
        assert client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "dispatched"}).status_code == 200
        assert client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "delivered"}).status_code == 200
        assert client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "cancelled"}).status_code == 409
        assert client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "packed"}).status_code == 409

        # Cancelled shipment blocks packing slip & label -> 409
        s_can = client.post(
            "/api/v1/shipping",
            json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "1"}]},
        )
        assert s_can.status_code == 201
        can_id = s_can.json()["id"]
        assert client.patch(f"/api/v1/shipping/{can_id}/status", json={"shipping_status": "cancelled"}).status_code == 200
        assert client.post(f"/api/v1/shipping/{can_id}/packing-slip").status_code == 409
        assert client.get(f"/api/v1/shipping/{can_id}/label").status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_m18_base_uom_residual_and_status_packing_slip_audit_rollback(monkeypatch):
    SessionLocal = _sqlite_m18_session_factory()
    client, _cid, _pid, oid, oi_id, _ful_id = _setup_client_and_order(
        SessionLocal, fulfill_qty="3", order_qty="3"
    )
    try:
        # Simulate box UoM factor 12 -> 3 boxes = 36 base units
        with SessionLocal() as s, s.begin():
            oi = s.execute(select(OrderItem).where(OrderItem.id == oi_id)).scalar_one()
            oi.base_uom_conversion_factor = Decimal("12.000000")
            oi.base_uom_quantity = Decimal("36.0000")
            oi.base_uom_fulfilled_quantity = Decimal("36.0000")

        s1 = client.post("/api/v1/shipping", json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "1"}]})
        s2 = client.post("/api/v1/shipping", json={"order_id": oid, "items": [{"order_item_id": oi_id, "quantity": "2"}]})
        assert s1.status_code == 201 and s2.status_code == 201
        assert Decimal(s1.json()["items"][0]["base_uom_quantity"]) == Decimal("12.0000")
        assert Decimal(s2.json()["items"][0]["base_uom_quantity"]) == Decimal("24.0000")

        sid = s1.json()["id"]

        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        monkeypatch.setattr(audit_service, "record_tier1_event", _boom)

        # Packing slip rollback on audit failure
        with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
            client.post(f"/api/v1/shipping/{sid}/packing-slip")
        with SessionLocal() as s:
            assert s.execute(select(PackingSlip).where(PackingSlip.shipment_id == sid)).scalars().all() == []

        # Status update rollback on audit failure
        with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
            client.patch(f"/api/v1/shipping/{sid}/status", json={"shipping_status": "packed"})
        with SessionLocal() as s:
            ship = s.execute(select(Shipment).where(Shipment.id == sid)).scalar_one()
            assert ship.shipping_status == "pending"
            evts = s.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == sid)).scalars().all()
            assert len(evts) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.skipif(
    not os.environ.get("NEXORA_TEST_MYSQL_URL"),
    reason="DEFERRED - external verification required: Live MySQL 8.x database required for real FOR UPDATE concurrency verification (set NEXORA_TEST_MYSQL_URL).",
)
def test_m18_mysql_concurrent_split_shipment_oversell_prevention():
    """Verify two concurrent MySQL sessions cannot collectively over-ship fulfilled quantity."""
    mysql_url = require_destructive_mysql_test_url(os.environ["NEXORA_TEST_MYSQL_URL"])
    engine = create_engine(mysql_url, pool_pre_ping=True, future=True)
    with engine.connect() as conn:
        active_db = str(conn.execute(text("SELECT DATABASE()")).scalar_one() or "").strip()
        assert active_db and active_db.lower() != "nexora_db" and "test" in active_db.lower(), (
            f"Unsafe active MySQL database '{active_db}' for destructive M18 concurrency test."
        )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    from app.schemas.shipping import ShipmentCreate, ShipmentItemCreate
    from app.services import shipping_service

    with SessionLocal() as s, s.begin():
        cust = Customer(customer_name="MySQL Conc", billing_address="1 Main", city="BLR", postal_code="560001")
        prod = Product(stock_code=f"MY-{uuid.uuid4().hex[:6]}", description="Conc SKU", current_unit_price=Decimal("10.00"))
        s.add_all([cust, prod])
        s.flush()
        s.add(Inventory(product_id=prod.id, current_quantity=Decimal("20.0000")))
        ord_row = Order(
            order_number=f"ORD-{uuid.uuid4().hex[:6]}",
            customer_id=cust.id,
            order_status="fulfilled",
            inventory_deducted=True,
            confirmed_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        s.add(ord_row)
        s.flush()
        oi = OrderItem(
            order_id=ord_row.id, product_id=prod.id, quantity=Decimal("5.0000"),
            fulfilled_quantity=Decimal("5.0000"), base_uom_quantity=Decimal("5.0000"),
            base_uom_fulfilled_quantity=Decimal("5.0000"), unit_price=Decimal("10.00"), line_total=Decimal("50.00"),
        )
        s.add(oi)
        s.flush()
        pid, oid, oi_id = prod.id, ord_row.id, oi.id
    op_ref = f"conc-{uuid.uuid4().hex[:8]}"

    def _attempt():
        with SessionLocal() as s, s.begin():
            return shipping_service.create_shipment(
                s,
                ShipmentCreate(
                    order_id=oid,
                    items=[ShipmentItemCreate(order_item_id=oi_id, quantity=Decimal("3"))],
                    operator_ref=op_ref,
                ),
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1, f2 = pool.submit(_attempt), pool.submit(_attempt)
        results = []
        for f in (f1, f2):
            try:
                f.result()
                results.append("ok")
            except Exception:
                results.append("err")

    assert results.count("ok") == 1
    assert results.count("err") == 1

    with SessionLocal() as s:
        ships = s.execute(select(Shipment).where(Shipment.order_id == oid)).scalars().all()
        assert len(ships) == 1
        items = s.execute(select(ShipmentItem).where(ShipmentItem.order_id == oid)).scalars().all()
        assert len(items) == 1
        assert Decimal(str(items[0].quantity)) == Decimal("3.0000")
        evts = s.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == ships[0].id)).scalars().all()
        assert len(evts) == 1
        oi_after = s.execute(select(OrderItem).where(OrderItem.id == oi_id)).scalar_one()
        assert Decimal(str(oi_after.fulfilled_quantity)) == Decimal("5.0000")
        inv_after = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
        assert Decimal(str(inv_after.current_quantity)) == Decimal("20.0000")
        audits = s.execute(
            select(AuditLog).where(AuditLog.module == "M18_SHIPPING", AuditLog.operator_ref == op_ref)
        ).scalars().all()
        assert len(audits) == 1
        assert audits[0].entity_id == str(ships[0].id)
        assert audits[0].outcome == "SUCCESS"


def test_m18_mysql_concurrency_test_enforces_shared_destructive_guard(monkeypatch: pytest.MonkeyPatch):
    """Verify M18 MySQL concurrency test enforces require_destructive_mysql_test_url before any DB engine/write."""
    monkeypatch.setenv("NEXORA_TEST_MYSQL_URL", "mysql+pymysql://root:pw@localhost:3306/nexora_db")
    monkeypatch.delenv("NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS", raising=False)

    with pytest.raises(RuntimeError, match="NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS"):
        test_m18_mysql_concurrent_split_shipment_oversell_prevention()

    monkeypatch.setenv("NEXORA_ALLOW_DESTRUCTIVE_MYSQL_TESTS", "1")
    with pytest.raises(RuntimeError, match="nexora_db|DB_NAME|test"):
        test_m18_mysql_concurrent_split_shipment_oversell_prevention()
