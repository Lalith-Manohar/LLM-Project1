"""Focused tests for NEXORA M16 — Return Intelligence backend."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.categories import get_audit_service
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import DemandAdjustment, Return
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m16_session_factory(m09_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    """Extend m09_session_factory with M05 orders and M16 returns SQLite tables."""
    with m09_session_factory() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_code VARCHAR(64) NOT NULL UNIQUE,
                    customer_name VARCHAR(255) NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT 1
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_number VARCHAR(64) NOT NULL UNIQUE,
                    customer_id INTEGER NOT NULL,
                    order_status VARCHAR(32) NOT NULL DEFAULT 'draft',
                    order_demand_type VARCHAR(32) NOT NULL DEFAULT 'recurring_replenishment',
                    requested_delivery_date DATE,
                    is_censored_demand BOOLEAN NOT NULL DEFAULT 0,
                    inventory_deducted BOOLEAN NOT NULL DEFAULT 0,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    subtotal NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    notes TEXT,
                    confirmed_at DATETIME,
                    cancelled_at DATETIME,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    quantity NUMERIC(14,4) NOT NULL,
                    fulfilled_quantity NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
                    base_uom_quantity NUMERIC(14,4) NOT NULL,
                    base_uom_fulfilled_quantity NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    unit_price NUMERIC(10,2) NOT NULL,
                    line_total NUMERIC(12,2) NOT NULL
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_number VARCHAR(64) NOT NULL,
                    order_id INTEGER,
                    order_fulfillment_id INTEGER,
                    customer_id INTEGER,
                    uci_customer_ref VARCHAR(64),
                    transaction_date DATETIME NOT NULL,
                    country VARCHAR(100) NOT NULL DEFAULT 'India',
                    transaction_type VARCHAR(32) NOT NULL DEFAULT 'standard',
                    source_origin VARCHAR(32) NOT NULL DEFAULT 'operational',
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    tax_rate NUMERIC(5,2) NOT NULL DEFAULT 0.00,
                    status VARCHAR(32) NOT NULL DEFAULT 'completed',
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS transaction_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id INTEGER NOT NULL,
                    order_id INTEGER,
                    order_item_id INTEGER,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    quantity NUMERIC(14,4) NOT NULL,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
                    base_uom_quantity NUMERIC(14,4) NOT NULL,
                    unit_price NUMERIC(10,2) NOT NULL,
                    line_total NUMERIC(12,2) NOT NULL
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS inventory_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    movement_type VARCHAR(32) NOT NULL,
                    quantity_delta NUMERIC(14,4) NOT NULL,
                    previous_quantity NUMERIC(14,4) NOT NULL,
                    resulting_quantity NUMERIC(14,4) NOT NULL,
                    reference_type VARCHAR(32) NOT NULL,
                    reference_id INTEGER,
                    reason VARCHAR(255),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64)
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS returns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    return_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) UNIQUE,
                    order_id INTEGER,
                    sale_id INTEGER,
                    invoice_id INTEGER,
                    return_status VARCHAR(32) NOT NULL DEFAULT 'requested',
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    total_refund_amount NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at DATETIME
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS return_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    return_id INTEGER NOT NULL,
                    order_id INTEGER,
                    order_item_id INTEGER,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    quantity NUMERIC(14,4) NOT NULL,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
                    base_uom_quantity NUMERIC(14,4) NOT NULL,
                    unit_price NUMERIC(10,2) NOT NULL,
                    line_refund NUMERIC(12,2) NOT NULL,
                    return_classification VARCHAR(32) NOT NULL,
                    disposition VARCHAR(32) NOT NULL,
                    reason VARCHAR(255) NOT NULL
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS demand_adjustments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    adjustment_key VARCHAR(128) NOT NULL UNIQUE,
                    order_id INTEGER NOT NULL,
                    order_item_id INTEGER NOT NULL,
                    return_id INTEGER,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    adjustment_reason VARCHAR(32) NOT NULL,
                    quantity_delta NUMERIC(14,4) NOT NULL,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL,
                    base_uom_quantity_delta NUMERIC(14,4) NOT NULL,
                    effective_date DATE NOT NULL,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.commit()
    return m09_session_factory


@pytest.fixture
def m16_client(m16_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with m16_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with LegacyAuthorizedTestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _seed_fulfilled_order(db: Session) -> dict[str, int]:
    db.execute(
        text(
            "INSERT INTO customers (id, customer_code, customer_name, is_active) "
            "VALUES (1, 'CUST-01', 'Acme Retail', 1)"
        )
    )
    # Catalog price is 250.00 now, but original order unit_price was 120.00!
    p1 = Product(
        stock_code="RET-101",
        description="Steel Bottle",
        base_uom="unit",
        current_unit_price=Decimal("250.00"),
        is_active=True,
    )
    db.add(p1)
    db.flush()

    db.add(
        Inventory(
            product_id=p1.id,
            current_quantity=Decimal("50.0000"),
            reserved_quantity=Decimal("0.0000"),
            minimum_stock=Decimal("10.0000"),
            safety_factor=Decimal("1.20"),
        )
    )

    order = Order(
        order_number="ORD-2026-0001",
        customer_id=1,
        order_status="fulfilled",
        requested_delivery_date=date(2026, 12, 1),
        inventory_deducted=True,
        currency_code="INR",
        subtotal=Decimal("600.00"),
        confirmed_at=datetime(2026, 12, 1, 9, 0, 0),
    )
    db.add(order)
    db.flush()

    oi = OrderItem(
        order_id=order.id,
        product_id=p1.id,
        uom_code="unit",
        quantity=Decimal("5.0000"),
        fulfilled_quantity=Decimal("5.0000"),
        base_uom_conversion_factor=Decimal("1.000000"),
        base_uom_quantity=Decimal("5.0000"),
        base_uom_fulfilled_quantity=Decimal("5.0000"),
        unit_price=Decimal("120.00"),
        line_total=Decimal("600.00"),
    )
    db.add(oi)
    db.commit()
    return {"product_id": p1.id, "order_id": order.id, "order_item_id": oi.id}


def test_partial_restock_damaged_over_return_and_refund_price(
    m16_client: TestClient,
    m16_session_factory: sessionmaker,
) -> None:
    with m16_session_factory() as db:
        ids = _seed_fulfilled_order(db)

    # 1. Partial return: 2 units excess_stock + restock -> refund = 2 * 120.00 = 240.00 (not 250.00 catalog!)
    r1 = m16_client.post(
        "/api/v1/returns",
        headers={"X-NEXORA-Workspace": "store_manager", "X-Correlation-ID": "corr-ret-1"},
        json={
            "order_id": ids["order_id"],
            "idempotency_key": "ret-idem-1",
            "items": [
                {
                    "order_item_id": ids["order_item_id"],
                    "product_id": ids["product_id"],
                    "quantity": "2.0000",
                    "return_classification": "excess_stock",
                    "disposition": "restock",
                    "reason": "Customer over-ordered",
                }
            ],
        },
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["return_status"] == "completed"
    assert Decimal(b1["total_refund_amount"]) == Decimal("240.00")
    assert Decimal(b1["items"][0]["unit_price"]) == Decimal("120.00")

    # Idempotency replay returns same return_number without double-restocking
    r1_replay = m16_client.post(
        "/api/v1/returns",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={
            "order_id": ids["order_id"],
            "idempotency_key": "ret-idem-1",
            "items": [
                {
                    "order_item_id": ids["order_item_id"],
                    "product_id": ids["product_id"],
                    "quantity": "2.0000",
                    "return_classification": "excess_stock",
                    "disposition": "restock",
                    "reason": "Customer over-ordered",
                }
            ],
        },
    )
    assert r1_replay.status_code == 201
    assert r1_replay.json()["id"] == b1["id"]

    # 2. Second partial return: 3 units defective + damaged -> completes 5/5; must NOT increase stock or create DemandAdjustment
    r2 = m16_client.post(
        "/api/v1/returns",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "order_id": ids["order_id"],
            "items": [
                {
                    "order_item_id": ids["order_item_id"],
                    "product_id": ids["product_id"],
                    "quantity": "3.0000",
                    "return_classification": "defective",
                    "disposition": "damaged",
                    "reason": "Dented cap",
                }
            ],
        },
    )
    assert r2.status_code == 201
    assert Decimal(r2.json()["total_refund_amount"]) == Decimal("360.00")

    # 3. Cumulative over-return (1 more unit when 5/5 already returned) -> 409
    r_over = m16_client.post(
        "/api/v1/returns",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={
            "order_id": ids["order_id"],
            "items": [
                {
                    "order_item_id": ids["order_item_id"],
                    "product_id": ids["product_id"],
                    "quantity": "1.0000",
                    "return_classification": "excess_stock",
                    "disposition": "restock",
                    "reason": "Too many",
                }
            ],
        },
    )
    assert r_over.status_code == 409

    with m16_session_factory() as db:
        inv = db.scalar(select(Inventory).where(Inventory.product_id == ids["product_id"]))
        assert inv is not None
        # Started 50 + 2 restocked = 52 (3 damaged did NOT increase stock)
        assert Decimal(inv.current_quantity) == Decimal("52.0000")

        mvs = db.scalars(select(InventoryMovement)).all()
        assert len(mvs) == 1
        assert mvs[0].movement_type == "return_restock"
        assert mvs[0].reference_type == "return"
        assert Decimal(mvs[0].quantity_delta) == Decimal("2.0000")

        das = db.scalars(select(DemandAdjustment)).all()
        assert len(das) == 1
        assert das[0].adjustment_reason == "excess_stock_return"
        assert Decimal(das[0].quantity_delta) == Decimal("-2.0000")


def test_validation_permissions_and_listing_detail_summary(
    m16_client: TestClient,
    m16_session_factory: sessionmaker,
) -> None:
    with m16_session_factory() as db:
        ids = _seed_fulfilled_order(db)

    # Defective with disposition=restock -> 422
    assert (
        m16_client.post(
            "/api/v1/returns",
            headers={"X-NEXORA-Workspace": "store_manager"},
            json={
                "order_id": ids["order_id"],
                "items": [
                    {
                        "order_item_id": ids["order_item_id"],
                        "product_id": ids["product_id"],
                        "quantity": "1.0000",
                        "return_classification": "defective",
                        "disposition": "restock",
                        "reason": "Broken",
                    }
                ],
            },
        ).status_code
        == 422
    )

    # Purchase Manager forbidden -> 403
    assert (
        m16_client.post(
            "/api/v1/returns",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={
                "order_id": ids["order_id"],
                "items": [
                    {
                        "order_item_id": ids["order_item_id"],
                        "product_id": ids["product_id"],
                        "quantity": "1.0000",
                        "return_classification": "excess_stock",
                        "disposition": "restock",
                        "reason": "Surplus",
                    }
                ],
            },
        ).status_code
        == 403
    )

    # Create valid return as inventory_staff
    created = m16_client.post(
        "/api/v1/returns",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={
            "order_id": ids["order_id"],
            "items": [
                {
                    "order_item_id": ids["order_item_id"],
                    "product_id": ids["product_id"],
                    "quantity": "1.0000",
                    "return_classification": "excess_stock",
                    "disposition": "restock",
                    "reason": "Surplus",
                }
            ],
        },
    )
    assert created.status_code == 201
    ret_id = created.json()["id"]

    lst = m16_client.get(
        "/api/v1/returns?disposition=restock",
        headers={"X-NEXORA-Workspace": "finance_staff"},
    )
    assert lst.status_code == 200
    assert lst.json()["total"] == 1

    det = m16_client.get(
        f"/api/v1/returns/{ret_id}",
        headers={"X-NEXORA-Workspace": "store_manager"},
    )
    assert det.status_code == 200
    assert det.json()["id"] == ret_id

    summary = m16_client.get(
        "/api/v1/intelligence/returns/summary",
        headers={"X-NEXORA-Workspace": "store_manager"},
    )
    assert summary.status_code == 200
    assert summary.json()["total_returns"] == 1
    assert Decimal(summary.json()["restocked_units"]) == Decimal("1.0000")


def test_audit_failure_rolls_back_entire_return(
    m16_client: TestClient,
    m16_session_factory: sessionmaker,
) -> None:
    with m16_session_factory() as db:
        ids = _seed_fulfilled_order(db)

    class _FailingAuditService:
        def record_tier1_event(self, *args, **kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        def record_tier2_event(self, *args, **kwargs):
            return None

    app.dependency_overrides[get_audit_service] = lambda: _FailingAuditService()
    try:
        resp = m16_client.post(
            "/api/v1/returns",
            headers={"X-NEXORA-Workspace": "store_manager"},
            json={
                "order_id": ids["order_id"],
                "items": [
                    {
                        "order_item_id": ids["order_item_id"],
                        "product_id": ids["product_id"],
                        "quantity": "2.0000",
                        "return_classification": "excess_stock",
                        "disposition": "restock",
                        "reason": "Surplus",
                    }
                ],
            },
        )
        assert resp.status_code == 500
    finally:
        app.dependency_overrides.pop(get_audit_service, None)

    with m16_session_factory() as db:
        assert len(db.scalars(select(Return)).all()) == 0
        assert len(db.scalars(select(InventoryMovement)).all()) == 0
        assert len(db.scalars(select(DemandAdjustment)).all()) == 0
        inv = db.scalar(select(Inventory).where(Inventory.product_id == ids["product_id"]))
        assert inv is not None
        assert Decimal(inv.current_quantity) == Decimal("50.0000")
