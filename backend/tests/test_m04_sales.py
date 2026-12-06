"""Focused M04 Sales Management & Tier 1 reversal tests."""

from decimal import Decimal
from fastapi.testclient import TestClient
import pandas as pd
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.repositories.analytics_repository import FIXED_POINT_SCALE
from app.services.analytics_service import AnalyticsService
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users


def _sqlite_m04_session_factory() -> sessionmaker[Session]:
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
        conn.execute(text(
            """
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uci_customer_ref VARCHAR(64),
                customer_name VARCHAR(150) NOT NULL,
                phone VARCHAR(50),
                email VARCHAR(255),
                billing_address TEXT NOT NULL,
                shipping_address TEXT,
                city VARCHAR(100) NOT NULL,
                state VARCHAR(100),
                postal_code VARCHAR(20) NOT NULL,
                country VARCHAR(100) NOT NULL DEFAULT 'India',
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code VARCHAR(50) NOT NULL UNIQUE,
                description VARCHAR(255) NOT NULL,
                category_id INTEGER,
                base_uom VARCHAR(32) NOT NULL DEFAULT 'unit',
                allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0,
                current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                lifecycle_stage VARCHAR(32) NOT NULL DEFAULT 'Introduction',
                is_uci_baseline BOOLEAN NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL UNIQUE,
                current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000,
                safety_factor NUMERIC(5, 2) NOT NULL DEFAULT 1.20,
                last_stock_update DATETIME,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE uom_conversions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL,
                conversion_to_base NUMERIC(12, 6) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                effective_to DATETIME
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number VARCHAR(64) NOT NULL,
                order_id INTEGER,
                order_fulfillment_id INTEGER,
                customer_id INTEGER,
                uci_customer_ref VARCHAR(64),
                transaction_date DATETIME NOT NULL,
                country VARCHAR(100) NOT NULL DEFAULT 'India',
                transaction_type VARCHAR(20) NOT NULL DEFAULT 'standard',
                source_origin VARCHAR(20) NOT NULL DEFAULT 'operational',
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
                tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                total_amount NUMERIC(12, 2) NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'completed',
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE transaction_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL,
                order_id INTEGER,
                order_item_id INTEGER,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                quantity NUMERIC(14, 4) NOT NULL,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                unit_price NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE inventory_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                movement_type VARCHAR(32) NOT NULL,
                quantity_delta NUMERIC(14, 4) NOT NULL,
                previous_quantity NUMERIC(14, 4) NOT NULL,
                resulting_quantity NUMERIC(14, 4) NOT NULL,
                reference_type VARCHAR(32) NOT NULL,
                reference_id INTEGER NOT NULL,
                reason VARCHAR(255),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module VARCHAR(64) NOT NULL,
                action VARCHAR(64) NOT NULL,
                entity_type VARCHAR(64) NOT NULL,
                entity_id VARCHAR(64) NOT NULL,
                outcome VARCHAR(16) NOT NULL,
                audit_tier VARCHAR(24) NOT NULL,
                idempotency_key VARCHAR(128),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL,
                operator_ref VARCHAR(64),
                correlation_id VARCHAR(64),
                before_values JSON,
                after_values JSON,
                error_summary VARCHAR(500),
                timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE audit_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                correlation_id VARCHAR(64),
                payload JSON NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 5,
                next_retry_at DATETIME,
                status VARCHAR(16) NOT NULL DEFAULT 'pending',
                last_error VARCHAR(500),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_demo_users(factory)
    return factory


def test_m04_direct_sale_inactive_customer_and_tier1_reversal():
    SessionLocal = _sqlite_m04_session_factory()
    with SessionLocal() as s, s.begin():
        c_act = Customer(customer_name="Active Co", billing_address="Addr 1", city="BLR", postal_code="560001", is_active=True)
        c_inact = Customer(customer_name="Inactive Co", billing_address="Addr 2", city="BLR", postal_code="560001", is_active=False)
        p = Product(stock_code="SALE-SKU-1", description="Sale Item", current_unit_price=Decimal("100.00"))
        s.add_all([c_act, c_inact, p])
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("10.0000")))
        cid_act, cid_inact, pid = c_act.id, c_inact.id, p.id

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = LegacyAuthorizedTestClient(app)
    try:
        # Inactive customer blocked with 409
        bad = client.post(
            "/api/v1/sales",
            json={"customer_id": cid_inact, "items": [{"product_id": pid, "quantity": "2"}]},
        )
        assert bad.status_code == 409

        # Record direct sale (2 * 100 + 18% tax = 236.00)
        ok = client.post(
            "/api/v1/sales",
            json={"customer_id": cid_act, "tax_rate": "18.00", "items": [{"product_id": pid, "quantity": "2"}]},
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert ok.status_code == 201
        sale = ok.json()
        assert sale["total_amount"] == "236.00"
        assert sale["currency_code"] == "INR"

        # Summary reflects 2 gross units (pre-tax line_total = 200.00)
        summ = client.get("/api/v1/sales/summary?source_origin=operational").json()
        assert summ["gross_units"] == "2.0000"
        assert summ["net_revenue"] == "200.00"

        # Reverse sale restores stock & emits Tier 1 audit
        rev = client.post(f"/api/v1/sales/{sale['id']}/reverse", json={"reason": "Customer cancelled"})
        assert rev.status_code == 200
        assert rev.json()["transaction_type"] == "return"
        assert rev.json()["total_amount"] == "-236.00"

        # Original sale stays completed (immutable); summary nets to 0.00
        orig_after = client.get(f"/api/v1/sales/{sale['id']}").json()
        assert orig_after["status"] == "completed"
        summ_after = client.get("/api/v1/sales/summary?source_origin=operational").json()
        assert summ_after["gross_units"] == "2.0000"
        assert summ_after["return_units"] == "2.0000"
        assert summ_after["net_units"] == "0.0000"
        assert summ_after["net_revenue"] == "0.00"

        # Re-reversing fails with 409
        rev2 = client.post(f"/api/v1/sales/{sale['id']}/reverse", json={"reason": "Duplicate"})
        assert rev2.status_code == 409

        with SessionLocal() as s:
            rows = s.execute(
                select(
                    Transaction.transaction_type,
                    Transaction.status,
                    Transaction.invoice_number,
                    Product.stock_code,
                    TransactionItem.line_total,
                    TransactionItem.base_uom_quantity,
                )
                .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
                .join(Product, Product.id == TransactionItem.product_id)
            ).all()
            df = pd.DataFrame(
                [
                    {
                        "transaction_type": r.transaction_type,
                        "status": r.status,
                        "invoice_number": r.invoice_number,
                        "stock_code": r.stock_code,
                        "amount_scaled": int(Decimal(str(r.line_total)) * FIXED_POINT_SCALE),
                        "qty_scaled": int(Decimal(str(r.base_uom_quantity)) * FIXED_POINT_SCALE),
                    }
                    for r in rows
                ]
            )
            bi_totals = AnalyticsService._compute_stream_totals(df)
            assert bi_totals["gross_revenue"] == Decimal("200.00")
            assert bi_totals["return_amount"] == Decimal("200.00")
            assert bi_totals["net_revenue"] == Decimal("0.00")

            inv = s.execute(select(Inventory).where(Inventory.product_id == pid)).scalar_one()
            assert Decimal(str(inv.current_quantity)) == Decimal("10.0000")
            mvs = s.execute(select(InventoryMovement)).scalars().all()
            assert [m.movement_type for m in mvs] == ["sale_fulfillment", "fulfillment_reversal"]
            audits = s.execute(select(AuditLog)).scalars().all()
            assert len(audits) == 1
            assert audits[0].action == "SALE_REVERSED"
    finally:
        app.dependency_overrides.clear()
