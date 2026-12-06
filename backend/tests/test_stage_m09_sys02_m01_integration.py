"""Focused integration tests for concrete M09 + SYS-02 wiring into M01 routes & services."""

from datetime import date
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog, AuditOutbox
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from app.services.inventory_foundation import (
    M09FractionalPolicyChecker,
    M09InventoryInitializer,
)
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users


@pytest.fixture()
def sqlite_full_m01_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys = ON"))
        for ddl in (
            """
            CREATE TABLE categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(100) NOT NULL UNIQUE,
                description VARCHAR(255),
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code VARCHAR(50) NOT NULL UNIQUE,
                description VARCHAR(255) NOT NULL,
                category_id INTEGER REFERENCES categories(id) ON DELETE RESTRICT,
                base_uom VARCHAR(32) NOT NULL DEFAULT 'unit',
                allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0,
                current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                lifecycle_stage VARCHAR(16) NOT NULL DEFAULT 'Introduction',
                is_uci_baseline BOOLEAN NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE uom_conversions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                uom_code VARCHAR(32) NOT NULL,
                conversion_to_base NUMERIC(12, 6) NOT NULL,
                effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                effective_to DATETIME,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                active_product_id INTEGER,
                active_uom_code VARCHAR(32),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64)
            )
            """,
            """
            CREATE TABLE inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL UNIQUE REFERENCES products(id) ON DELETE RESTRICT,
                current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000,
                safety_factor NUMERIC(4, 2) NOT NULL DEFAULT 1.20,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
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
            """,
            """
            CREATE TABLE suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_name VARCHAR(150) NOT NULL,
                contact_person VARCHAR(100),
                email VARCHAR(255),
                phone VARCHAR(50),
                address TEXT,
                lead_time_days INTEGER,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number VARCHAR(64) NOT NULL UNIQUE,
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                order_status VARCHAR(32) NOT NULL DEFAULT 'draft',
                order_demand_type VARCHAR(32) NOT NULL DEFAULT 'recurring_replenishment',
                requested_delivery_date DATE,
                is_censored_demand BOOLEAN NOT NULL DEFAULT 0,
                inventory_deducted BOOLEAN NOT NULL DEFAULT 0,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                subtotal NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                notes TEXT,
                confirmed_at DATETIME,
                cancelled_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                uom_code VARCHAR(32) NOT NULL,
                quantity NUMERIC(14, 4) NOT NULL,
                fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                base_uom_fulfilled_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                unit_price NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """,
            """
            CREATE TABLE purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                po_number VARCHAR(64) NOT NULL UNIQUE,
                supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
                order_status VARCHAR(32) NOT NULL DEFAULT 'draft',
                order_date DATE NOT NULL,
                expected_delivery_date DATE,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                total_cost NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                approval_tier VARCHAR(32),
                applied_tier1_limit NUMERIC(12, 2),
                escalation_required BOOLEAN NOT NULL DEFAULT 0,
                escalation_reason VARCHAR(255),
                split_review_flagged BOOLEAN NOT NULL DEFAULT 0,
                created_workspace VARCHAR(32),
                created_action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                created_operator_ref VARCHAR(64),
                reviewed_workspace VARCHAR(32),
                reviewed_action_source VARCHAR(16),
                reviewed_operator_ref VARCHAR(64),
                review_notes TEXT,
                reviewed_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE purchase_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
                supplier_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL REFERENCES products(id),
                supplier_product_id INTEGER,
                supplier_product_code_snapshot VARCHAR(64),
                lead_time_days_snapshot INTEGER,
                moq_snapshot NUMERIC(14, 4),
                uom_code VARCHAR(32) NOT NULL,
                ordered_quantity NUMERIC(14, 4) NOT NULL,
                received_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_ordered_quantity NUMERIC(14, 4) NOT NULL,
                base_uom_received_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                unit_cost NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """,
            """
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                module VARCHAR(64) NOT NULL,
                action VARCHAR(64) NOT NULL,
                entity_type VARCHAR(64) NOT NULL,
                entity_id VARCHAR(64),
                outcome VARCHAR(16) NOT NULL,
                audit_tier VARCHAR(32) NOT NULL,
                action_source VARCHAR(16) NOT NULL,
                selected_workspace VARCHAR(32),
                operator_ref VARCHAR(64),
                correlation_id VARCHAR(64) NOT NULL,
                idempotency_key VARCHAR(128) UNIQUE,
                before_values JSON,
                after_values JSON,
                error_summary VARCHAR(500)
            )
            """,
            """
            CREATE TABLE audit_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                correlation_id VARCHAR(64) NOT NULL,
                payload JSON NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 5,
                next_retry_at DATETIME,
                status VARCHAR(16) NOT NULL DEFAULT 'pending',
                last_error VARCHAR(500),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ):
            conn.execute(text(ddl))

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_demo_users(factory)
    try:
        yield factory
    finally:
        engine.dispose()


def test_m09_initializer_creates_defaults_and_blocks_duplicates(sqlite_full_m01_factory):
    initializer = M09InventoryInitializer()
    with sqlite_full_m01_factory() as db:
        with db.begin():
            prod = Product(stock_code="M09-1", description="Init Test")
            db.add(prod)
            db.flush()

            inv = initializer.initialize_product_inventory(db, product_id=prod.id)
            assert inv.current_quantity == Decimal("0.0000")
            assert inv.reserved_quantity == Decimal("0.0000")
            assert inv.minimum_stock == Decimal("10.0000")
            assert inv.safety_factor == Decimal("1.20")

            with pytest.raises(ValueError, match="already exists"):
                initializer.initialize_product_inventory(db, product_id=prod.id)


def test_m09_fractional_policy_checker_detects_inventory_and_open_commitments(sqlite_full_m01_factory):
    checker = M09FractionalPolicyChecker()
    with sqlite_full_m01_factory() as db:
        with db.begin():
            cust = Customer(
                customer_name="Test Cust",
                billing_address="123 Market St",
                city="Bengaluru",
                postal_code="560001",
            )
            sup = Supplier(supplier_name="Test Sup")
            prod = Product(stock_code="FRAC-CHK", description="Bulk Item", allow_fractional_qty=True)
            db.add_all([cust, sup, prod])
            db.flush()

            inv = Inventory(
                product_id=prod.id,
                current_quantity=Decimal("5.0000"),
                reserved_quantity=Decimal("0.0000"),
            )
            db.add(inv)
            db.flush()

            assert checker.has_fractional_inventory_or_commitments(db, product_id=prod.id) == (False, False)

            # Fractional inventory blocks disabling
            inv.current_quantity = Decimal("5.2500")
            db.flush()
            assert checker.has_fractional_inventory_or_commitments(db, product_id=prod.id) == (True, False)

            inv.current_quantity = Decimal("5.0000")
            order = Order(order_number="ORD-1", customer_id=cust.id, order_status="confirmed")
            db.add(order)
            db.flush()
            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=prod.id,
                    uom_code="unit",
                    quantity=Decimal("2.5000"),
                    base_uom_quantity=Decimal("2.5000"),
                    unit_price=Decimal("10.00"),
                    line_total=Decimal("25.00"),
                )
            )
            db.flush()
            assert checker.has_fractional_inventory_or_commitments(db, product_id=prod.id) == (False, True)

            # Fulfilled order no longer blocks
            order.order_status = "fulfilled"
            db.flush()
            assert checker.has_fractional_inventory_or_commitments(db, product_id=prod.id) == (False, False)

            # Open PO with fractional remaining qty blocks
            po = PurchaseOrder(
                po_number="PO-1",
                supplier_id=sup.id,
                order_status="approved",
                order_date=date(2026, 12, 1),
            )
            db.add(po)
            db.flush()
            db.add(
                PurchaseOrderItem(
                    purchase_order_id=po.id,
                    supplier_id=sup.id,
                    product_id=prod.id,
                    uom_code="unit",
                    ordered_quantity=Decimal("3.7500"),
                    base_uom_ordered_quantity=Decimal("3.7500"),
                    unit_cost=Decimal("8.00"),
                    line_total=Decimal("30.00"),
                )
            )
            db.flush()
            assert checker.has_fractional_inventory_or_commitments(db, product_id=prod.id) == (False, True)


def test_m01_routes_work_end_to_end_without_503_using_concrete_m09_and_sys02(sqlite_full_m01_factory):
    def override_db():
        db = sqlite_full_m01_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    try:
        client = LegacyAuthorizedTestClient(app)
        headers = {"X-NEXORA-Workspace": "Store Manager (Admin)", "X-Correlation-ID": "corr-real-1"}

        # 1. Category create & update (concrete SYS-02)
        cat_resp = client.post("/api/v1/categories", json={"name": "Hardware"}, headers=headers)
        assert cat_resp.status_code == 201
        cat_id = cat_resp.json()["id"]

        cat_upd = client.put(f"/api/v1/categories/{cat_id}", json={"name": "Hardware Pro"}, headers=headers)
        assert cat_upd.status_code == 200

        # 2. Product create (concrete M09 InventoryInitializer + SYS-02)
        prod_resp = client.post(
            "/api/v1/products",
            json={
                "stock_code": "real-sku-1",
                "description": "Barcode Reader",
                "category_id": cat_id,
                "allow_fractional_qty": True,
                "current_unit_price": "1500.00",
            },
            headers=headers,
        )
        assert prod_resp.status_code == 201
        prod_id = prod_resp.json()["id"]

        # Duplicate product returns 409 and does not create extra inventory/outbox rows
        dup_resp = client.post(
            "/api/v1/products",
            json={"stock_code": "REAL-SKU-1", "description": "Duplicate"},
            headers=headers,
        )
        assert dup_resp.status_code == 409

        # 3. Product update disabling fractional qty (concrete M09FractionalPolicyChecker)
        upd_resp = client.put(
            f"/api/v1/products/{prod_id}",
            json={
                "description": "Barcode Reader v2",
                "category_id": cat_id,
                "allow_fractional_qty": False,
                "current_unit_price": "1550.00",
            },
            headers=headers,
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json()["allow_fractional_qty"] is False

        # 4. Product status deactivate
        status_resp = client.patch(
            f"/api/v1/products/{prod_id}/status",
            json={"is_active": False},
            headers=headers,
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["is_active"] is False

        # 5. UoM conversion rollover (Tier 1 AuditLog)
        uom_resp = client.post(
            f"/api/v1/products/{prod_id}/uom-conversions",
            json={"uom_code": "box", "conversion_to_base": "10.000000"},
            headers=headers,
        )
        assert uom_resp.status_code == 201

        with sqlite_full_m01_factory() as db:
            inv_rows = db.execute(select(Inventory).where(Inventory.product_id == prod_id)).scalars().all()
            assert len(inv_rows) == 1
            outbox_actions = [
                row.payload["action"]
                for row in db.execute(select(AuditOutbox).order_by(AuditOutbox.id)).scalars().all()
            ]
            assert outbox_actions == [
                "CATEGORY_CREATED",
                "CATEGORY_UPDATED",
                "PRODUCT_CREATED",
                "PRODUCT_UPDATED",
                "PRODUCT_DEACTIVATED",
            ]
            tier1_logs = db.execute(select(AuditLog)).scalars().all()
            assert len(tier1_logs) == 1
            assert tier1_logs[0].action == "UOM_CONVERSION_UPDATED"
    finally:
        app.dependency_overrides.clear()
