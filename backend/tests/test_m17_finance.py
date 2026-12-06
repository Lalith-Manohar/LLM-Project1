"""Focused tests for NEXORA M17 — Billing & Finance backend."""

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
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice, Payment, Refund
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import Return
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m17_session_factory(m09_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    """Extend m09_session_factory with full Customer, Order, Return, and Finance SQLite tables."""
    with m09_session_factory() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS customers (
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
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS operational_settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    setting_key VARCHAR(100) NOT NULL UNIQUE,
                    setting_value JSON NOT NULL,
                    default_value JSON NOT NULL,
                    min_bound NUMERIC(14,4),
                    max_bound NUMERIC(14,4),
                    value_type VARCHAR(16) NOT NULL,
                    domain VARCHAR(32) NOT NULL,
                    description VARCHAR(255) NOT NULL,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    operator_ref VARCHAR(64),
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS uom_conversions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL,
                    conversion_to_base NUMERIC(12,6) NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    effective_to DATETIME,
                    active_product_id INTEGER,
                    active_uom_code VARCHAR(32),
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
                CREATE TABLE IF NOT EXISTS invoices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) UNIQUE,
                    order_id INTEGER,
                    order_fulfillment_id INTEGER UNIQUE,
                    customer_id INTEGER NOT NULL,
                    billing_snapshot JSON NOT NULL,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    invoice_date DATE NOT NULL,
                    subtotal NUMERIC(12,2) NOT NULL,
                    tax_rate NUMERIC(5,2) NOT NULL,
                    tax_amount NUMERIC(12,2) NOT NULL,
                    grand_total NUMERIC(12,2) NOT NULL,
                    amount_paid NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    payment_status VARCHAR(32) NOT NULL DEFAULT 'unpaid',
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
                CREATE TABLE IF NOT EXISTS invoice_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_id INTEGER NOT NULL,
                    order_id INTEGER,
                    order_item_id INTEGER,
                    product_id INTEGER NOT NULL,
                    description VARCHAR(255) NOT NULL,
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
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_id INTEGER NOT NULL,
                    idempotency_key VARCHAR(128) UNIQUE,
                    payment_reference VARCHAR(100),
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    amount NUMERIC(12,2) NOT NULL,
                    payment_method VARCHAR(32) NOT NULL,
                    payment_date DATE NOT NULL,
                    notes VARCHAR(255),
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
                CREATE TABLE IF NOT EXISTS credit_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    credit_note_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) UNIQUE,
                    invoice_id INTEGER NOT NULL,
                    return_id INTEGER,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    amount NUMERIC(12,2) NOT NULL,
                    reason TEXT NOT NULL,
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
                CREATE TABLE IF NOT EXISTS refunds (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    refund_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                    payout_batch_ref VARCHAR(64),
                    invoice_id INTEGER NOT NULL,
                    credit_note_id INTEGER NOT NULL,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    amount NUMERIC(12,2) NOT NULL,
                    refund_method VARCHAR(32) NOT NULL,
                    refund_reference VARCHAR(100),
                    refund_status VARCHAR(32) NOT NULL DEFAULT 'pending',
                    notes VARCHAR(255),
                    refunded_at DATETIME,
                    cancelled_at DATETIME,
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
def m17_client(m17_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with m17_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with LegacyAuthorizedTestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _seed_customer_product_order(db: Session) -> dict[str, int]:
    c_active = Customer(
        customer_name="Acme Retail",
        billing_address="10 MG Road",
        city="Bengaluru",
        state="KA",
        postal_code="560001",
        country="India",
        email="billing@acme.in",
        is_active=True,
    )
    c_inactive = Customer(
        customer_name="Dormant Corp",
        billing_address="99 Old St",
        city="Pune",
        postal_code="411001",
        country="India",
        is_active=False,
    )
    p = Product(
        stock_code="FIN-101",
        description="Steel Bottle",
        base_uom="unit",
        current_unit_price=Decimal("100.00"),
        is_active=True,
    )
    db.add_all([c_active, c_inactive, p])
    db.flush()

    db.add(
        Inventory(
            product_id=p.id,
            current_quantity=Decimal("50.0000"),
            reserved_quantity=Decimal("0.0000"),
            minimum_stock=Decimal("10.0000"),
            safety_factor=Decimal("1.20"),
        )
    )
    order = Order(
        order_number="ORD-FIN-1",
        customer_id=c_active.id,
        order_status="fulfilled",
        inventory_deducted=True,
        currency_code="INR",
        subtotal=Decimal("500.00"),
        confirmed_at=datetime(2026, 12, 1, 9, 0, 0),
    )
    db.add(order)
    db.flush()
    oi = OrderItem(
        order_id=order.id,
        product_id=p.id,
        uom_code="unit",
        quantity=Decimal("5.0000"),
        fulfilled_quantity=Decimal("5.0000"),
        base_uom_conversion_factor=Decimal("1.000000"),
        base_uom_quantity=Decimal("5.0000"),
        base_uom_fulfilled_quantity=Decimal("5.0000"),
        unit_price=Decimal("100.00"),
        line_total=Decimal("500.00"),
    )
    db.add(oi)
    db.commit()
    return {
        "customer_id": c_active.id,
        "inactive_customer_id": c_inactive.id,
        "product_id": p.id,
        "order_id": order.id,
        "order_item_id": oi.id,
    }


def test_tax_settings_frozen_invoice_snapshot_and_immutability(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)

    # Finance staff cannot update tax settings -> 403
    assert (
        m17_client.put(
            "/api/v1/settings/finance",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={"default_tax_rate": "18.00"},
        ).status_code
        == 403
    )

    # Store manager sets tax rate to 18.00%
    tax_set = m17_client.put(
        "/api/v1/settings/finance",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={"default_tax_rate": "18.00"},
    )
    assert tax_set.status_code == 200
    assert Decimal(tax_set.json()["default_tax_rate"]) == Decimal("18.00")

    # Standalone invoice for inactive customer -> 409
    assert (
        m17_client.post(
            "/api/v1/invoices",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={
                "customer_id": ids["inactive_customer_id"],
                "items": [{"product_id": ids["product_id"], "quantity": "2.0000"}],
            },
        ).status_code
        == 409
    )

    # Create invoice 1 at 18% tax: 2 * 100.00 = 200.00 + 36.00 = 236.00 INR
    inv1 = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "items": [{"product_id": ids["product_id"], "quantity": "2.0000"}],
        },
    )
    assert inv1.status_code == 201
    b1 = inv1.json()
    assert b1["currency_code"] == "INR"
    assert Decimal(b1["subtotal"]) == Decimal("200.00")
    assert Decimal(b1["tax_rate"]) == Decimal("18.00")
    assert Decimal(b1["tax_amount"]) == Decimal("36.00")
    assert Decimal(b1["grand_total"]) == Decimal("236.00")
    assert b1["billing_snapshot"]["customer_name"] == "Acme Retail"

    # Change tax rate to 12.00% -> existing inv1 retains 18.00%
    m17_client.put(
        "/api/v1/settings/finance",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={"default_tax_rate": "12.00"},
    )
    fetched1 = m17_client.get(
        f"/api/v1/invoices/{b1['id']}", headers={"X-NEXORA-Workspace": "finance_staff"}
    ).json()
    assert Decimal(fetched1["tax_rate"]) == Decimal("18.00")

    # Delete invoice forbidden -> 405
    assert (
        m17_client.delete(
            f"/api/v1/invoices/{b1['id']}", headers={"X-NEXORA-Workspace": "store_manager"}
        ).status_code
        == 405
    )


def test_payments_idempotency_m16_credit_notes_refunds_and_reconciliation(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)

    inv = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "order_id": ids["order_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "order_item_id": ids["order_item_id"],
                    "quantity": "5.0000",
                    "unit_price": "100.00",
                }
            ],
        },
    ).json()
    inv_id = inv["id"]  # grand_total = 500.00

    # Partial payment 200.00 with idempotency_key
    p1 = m17_client.post(
        f"/api/v1/invoices/{inv_id}/payments",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"amount": "200.00", "payment_method": "bank_transfer", "idempotency_key": "pay-1"},
    )
    assert p1.status_code == 201
    # Replay same key -> returns same payment without double counting
    p1_replay = m17_client.post(
        f"/api/v1/invoices/{inv_id}/payments",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"amount": "200.00", "payment_method": "bank_transfer", "idempotency_key": "pay-1"},
    )
    assert p1_replay.status_code == 201
    assert p1_replay.json()["id"] == p1.json()["id"]

    inv_mid = m17_client.get(
        f"/api/v1/invoices/{inv_id}", headers={"X-NEXORA-Workspace": "finance_staff"}
    ).json()
    assert inv_mid["payment_status"] == "partially_paid"
    assert Decimal(inv_mid["amount_paid"]) == Decimal("200.00")

    # Overpayment (> remaining 300.00) -> 409
    assert (
        m17_client.post(
            f"/api/v1/invoices/{inv_id}/payments",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={"amount": "350.00", "payment_method": "cash"},
        ).status_code
        == 409
    )

    # Seed M16 return linked to inv_id with total_refund_amount = 150.00
    with m17_session_factory() as db:
        ret = Return(
            return_number="RMA-FIN-1",
            order_id=ids["order_id"],
            invoice_id=inv_id,
            return_status="completed",
            currency_code="INR",
            total_refund_amount=Decimal("150.00"),
            completed_at=datetime(2026, 12, 4, 12, 0, 0),
        )
        db.add(ret)
        db.commit()
        ret_id = ret.id

    # Return-linked CreditNote uses M16 total_refund_amount (150.00) and does NOT auto-create a Refund
    cn1 = m17_client.post(
        "/api/v1/credit-notes",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"invoice_id": inv_id, "return_id": ret_id, "reason": "Returned 1.5 units"},
    )
    assert cn1.status_code == 201
    assert Decimal(cn1.json()["amount"]) == Decimal("150.00")

    # Duplicate credit note for same return -> 409
    assert (
        m17_client.post(
            "/api/v1/credit-notes",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={"invoice_id": inv_id, "return_id": ret_id, "reason": "Duplicate"},
        ).status_code
        == 409
    )

    # Over-credit (> 500 - 150 = 350) -> 409
    assert (
        m17_client.post(
            "/api/v1/credit-notes",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={"invoice_id": inv_id, "amount": "400.00", "reason": "Too much"},
        ).status_code
        == 409
    )

    # Over-refund (> 150.00 credit note) -> 409
    assert (
        m17_client.post(
            "/api/v1/refunds",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={
                "invoice_id": inv_id,
                "credit_note_id": cn1.json()["id"],
                "amount": "200.00",
                "refund_method": "bank_transfer",
            },
        ).status_code
        == 409
    )

    # Valid refund 100.00
    ref1 = m17_client.post(
        "/api/v1/refunds",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "invoice_id": inv_id,
            "credit_note_id": cn1.json()["id"],
            "amount": "100.00",
            "refund_method": "bank_transfer",
        },
    )
    assert ref1.status_code == 201
    assert ref1.json()["refund_status"] == "completed"

    # Reconciliation: invoiced=500, paid=200, credited=150, refunded=100, outstanding=(500-150)-200=150
    recon = m17_client.get(
        "/api/v1/finance/reconciliation", headers={"X-NEXORA-Workspace": "finance_staff"}
    )
    assert recon.status_code == 200
    rb = recon.json()
    assert Decimal(rb["total_invoiced"]) == Decimal("500.00")
    assert Decimal(rb["total_paid"]) == Decimal("200.00")
    assert Decimal(rb["total_credited"]) == Decimal("150.00")
    assert Decimal(rb["total_refunded"]) == Decimal("100.00")
    assert Decimal(rb["outstanding_collectible_balance"]) == Decimal("150.00")


def test_workspace_isolation_and_audit_failure_rollback(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)

    # Unauthorized workspace (inventory_staff / purchase_manager) -> 403
    assert (
        m17_client.get(
            "/api/v1/invoices", headers={"X-NEXORA-Workspace": "inventory_staff"}
        ).status_code
        == 403
    )

    class _FailingAuditService:
        def record_tier1_event(self, *args, **kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        def record_tier2_event(self, *args, **kwargs):
            return None

    app.dependency_overrides[get_audit_service] = lambda: _FailingAuditService()
    try:
        resp = m17_client.post(
            "/api/v1/invoices",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={
                "customer_id": ids["customer_id"],
                "items": [{"product_id": ids["product_id"], "quantity": "1.0000"}],
            },
        )
        assert resp.status_code == 500
    finally:
        app.dependency_overrides.pop(get_audit_service, None)

    with m17_session_factory() as db:
        assert len(db.scalars(select(Invoice)).all()) == 0


def test_non_completed_return_rejected_and_invoice_number_collision_retry(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)
        # Seed an invoice whose number already occupies the next MAX(id)+1 slot
        yr = date.today().year
        inv_seed = Invoice(
            invoice_number=f"INV-{yr}-000002",
            order_id=ids["order_id"],
            customer_id=ids["customer_id"],
            billing_snapshot={"customer_name": "Acme Retail"},
            currency_code="INR",
            invoice_date=date.today(),
            subtotal=Decimal("100.00"),
            tax_rate=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            grand_total=Decimal("100.00"),
            amount_paid=Decimal("0.00"),
            payment_status="unpaid",
        )
        db.add(inv_seed)
        db.flush()
        ret_pending = Return(
            return_number="RMA-REQ-1",
            order_id=ids["order_id"],
            invoice_id=inv_seed.id,
            return_status="requested",
            currency_code="INR",
            total_refund_amount=Decimal("50.00"),
            completed_at=None,
        )
        db.add(ret_pending)
        db.commit()
        inv_id = inv_seed.id
        ret_id = ret_pending.id

    # Non-completed return cannot generate a credit note -> 409
    cn_bad = m17_client.post(
        "/api/v1/credit-notes",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"invoice_id": inv_id, "return_id": ret_id, "reason": "Pending return"},
    )
    assert cn_bad.status_code == 409

    # Creating a new invoice collides on INV-{yr}-000002 and retries to INV-{yr}-000003
    inv_new = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "items": [{"product_id": ids["product_id"], "quantity": "1.0000"}],
        },
    )
    assert inv_new.status_code == 201
    assert inv_new.json()["invoice_number"] == f"INV-{date.today().year}-000003"


def test_refund_idempotency_replay_and_conflict(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)

    inv = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "items": [{"product_id": ids["product_id"], "quantity": "3.0000"}],
        },
    ).json()
    cn = m17_client.post(
        "/api/v1/credit-notes",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"invoice_id": inv["id"], "amount": "200.00", "reason": "Partial credit"},
    ).json()

    r1 = m17_client.post(
        "/api/v1/refunds",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "invoice_id": inv["id"],
            "credit_note_id": cn["id"],
            "amount": "100.00",
            "refund_method": "bank_transfer",
            "idempotency_key": "ref-idem-001",
        },
    )
    assert r1.status_code == 201

    # Replay same key + same payload -> returns original refund without creating another
    r1_replay = m17_client.post(
        "/api/v1/refunds",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "invoice_id": inv["id"],
            "credit_note_id": cn["id"],
            "amount": "100.00",
            "refund_method": "bank_transfer",
            "idempotency_key": "ref-idem-001",
        },
    )
    assert r1_replay.status_code == 201
    assert r1_replay.json()["id"] == r1.json()["id"]

    # Reuse key with different amount -> 409 Conflict
    r_conflict = m17_client.post(
        "/api/v1/refunds",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "invoice_id": inv["id"],
            "credit_note_id": cn["id"],
            "amount": "150.00",
            "refund_method": "bank_transfer",
            "idempotency_key": "ref-idem-001",
        },
    )
    assert r_conflict.status_code == 409

    with m17_session_factory() as db:
        assert len(db.scalars(select(Refund)).all()) == 1


def test_reconciliation_date_filters(
    m17_client: TestClient,
    m17_session_factory: sessionmaker,
) -> None:
    with m17_session_factory() as db:
        ids = _seed_customer_product_order(db)

    # Inv 1 on 2026-11-01: 100.00, paid 40.00
    inv1 = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "invoice_date": "2026-11-01",
            "items": [{"product_id": ids["product_id"], "quantity": "1.0000"}],
        },
    ).json()
    m17_client.post(
        f"/api/v1/invoices/{inv1['id']}/payments",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"amount": "40.00", "payment_method": "cash"},
    )

    # Inv 2 on 2026-11-15: 200.00, credited 50.00, refunded 20.00
    inv2 = m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "invoice_date": "2026-11-15",
            "items": [{"product_id": ids["product_id"], "quantity": "2.0000"}],
        },
    ).json()
    cn2 = m17_client.post(
        "/api/v1/credit-notes",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={"invoice_id": inv2["id"], "amount": "50.00", "reason": "Credit"},
    ).json()
    m17_client.post(
        "/api/v1/refunds",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "invoice_id": inv2["id"],
            "credit_note_id": cn2["id"],
            "amount": "20.00",
            "refund_method": "bank_transfer",
        },
    )

    # Inv 3 on 2026-12-01: 300.00
    m17_client.post(
        "/api/v1/invoices",
        headers={"X-NEXORA-Workspace": "finance_staff"},
        json={
            "customer_id": ids["customer_id"],
            "invoice_date": "2026-12-01",
            "items": [{"product_id": ids["product_id"], "quantity": "3.0000"}],
        },
    )

    # date_from only (>= 2026-11-15) -> Inv 2 + Inv 3 = 500.00
    r_from = m17_client.get(
        "/api/v1/finance/reconciliation?date_from=2026-11-15",
        headers={"X-NEXORA-Workspace": "finance_staff"},
    ).json()
    assert r_from["invoice_count"] == 2
    assert Decimal(r_from["total_invoiced"]) == Decimal("500.00")
    assert Decimal(r_from["total_credited"]) == Decimal("50.00")
    assert Decimal(r_from["total_refunded"]) == Decimal("20.00")
    assert Decimal(r_from["outstanding_collectible_balance"]) == Decimal("450.00")

    # date_to only (<= 2026-11-15) -> Inv 1 + Inv 2 = 300.00
    r_to = m17_client.get(
        "/api/v1/finance/reconciliation?date_to=2026-11-15",
        headers={"X-NEXORA-Workspace": "finance_staff"},
    ).json()
    assert r_to["invoice_count"] == 2
    assert Decimal(r_to["total_invoiced"]) == Decimal("300.00")
    assert Decimal(r_to["total_paid"]) == Decimal("40.00")
    assert Decimal(r_to["outstanding_collectible_balance"]) == Decimal("210.00")

    # Both date_from & date_to (2026-11-10 .. 2026-11-20) -> Inv 2 only = 200.00
    r_both = m17_client.get(
        "/api/v1/finance/reconciliation?date_from=2026-11-10&date_to=2026-11-20",
        headers={"X-NEXORA-Workspace": "finance_staff"},
    ).json()
    assert r_both["invoice_count"] == 1
    assert Decimal(r_both["total_invoiced"]) == Decimal("200.00")
    assert Decimal(r_both["total_credited"]) == Decimal("50.00")
    assert Decimal(r_both["total_refunded"]) == Decimal("20.00")
    assert Decimal(r_both["outstanding_collectible_balance"]) == Decimal("150.00")
