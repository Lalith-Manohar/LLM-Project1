"""Focused backend tests for NEXORA M13 — Price & Revenue Intelligence."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime
from decimal import Decimal

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.category import Category
from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice, InvoiceItem, Refund
from app.models.monitoring import Alert, AnomalyEvent
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.returns import Return, ReturnItem
from app.models.supplier import Supplier
from app.models.transaction import Transaction, TransactionItem
from app.repositories.analytics_repository import FIXED_POINT_SCALE, HybridAnalyticsRepository
from app.services.price_revenue_service import PriceRevenueService, price_revenue_service
from tests.test_m17_finance import m17_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m13_session_factory(m17_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    """Extend m17_session_factory with transactions, POs, and monitoring tables for M13."""
    with m17_session_factory() as db:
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
                    transaction_type VARCHAR(16) NOT NULL DEFAULT 'standard',
                    source_origin VARCHAR(16) NOT NULL DEFAULT 'operational',
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    tax_rate NUMERIC(5,2) NOT NULL DEFAULT 0.00,
                    tax_amount NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    total_amount NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    status VARCHAR(16) NOT NULL DEFAULT 'completed',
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
                CREATE TABLE IF NOT EXISTS suppliers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_name VARCHAR(150) NOT NULL,
                    contact_person VARCHAR(100),
                    phone VARCHAR(50),
                    email VARCHAR(255),
                    address TEXT,
                    lead_time_days INTEGER,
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
                CREATE TABLE IF NOT EXISTS purchase_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    po_number VARCHAR(64) NOT NULL UNIQUE,
                    supplier_id INTEGER NOT NULL,
                    order_status VARCHAR(24) NOT NULL DEFAULT 'draft',
                    order_date DATE NOT NULL,
                    expected_delivery_date DATE,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    total_cost NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    approval_tier VARCHAR(24),
                    applied_tier1_limit NUMERIC(12,2),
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
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS purchase_order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_id INTEGER NOT NULL,
                    supplier_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    supplier_product_id INTEGER,
                    supplier_product_code_snapshot VARCHAR(64),
                    lead_time_days_snapshot INTEGER,
                    moq_snapshot NUMERIC(14,4),
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    ordered_quantity NUMERIC(14,4) NOT NULL,
                    received_quantity NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
                    base_uom_ordered_quantity NUMERIC(14,4) NOT NULL,
                    base_uom_received_quantity NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    unit_cost NUMERIC(10,2) NOT NULL,
                    line_total NUMERIC(12,2) NOT NULL
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS anomaly_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER,
                    reference_type VARCHAR(64),
                    reference_id INTEGER,
                    anomaly_type VARCHAR(32) NOT NULL,
                    detection_method VARCHAR(32) NOT NULL,
                    severity VARCHAR(16) NOT NULL,
                    detection_date DATE NOT NULL,
                    observed_value NUMERIC(14,4) NOT NULL,
                    expected_baseline NUMERIC(14,4),
                    deviation_score NUMERIC(8,4),
                    is_censored_context BOOLEAN NOT NULL DEFAULT 0,
                    details JSON NOT NULL,
                    applied_thresholds_snapshot JSON,
                    action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    detected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_module VARCHAR(32) NOT NULL,
                    alert_type VARCHAR(64) NOT NULL,
                    severity VARCHAR(16) NOT NULL,
                    alert_status VARCHAR(16) NOT NULL DEFAULT 'active',
                    active_dedup_key VARCHAR(160),
                    entity_type VARCHAR(64),
                    entity_id INTEGER,
                    title VARCHAR(255) NOT NULL,
                    message TEXT NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.commit()
    return m17_session_factory


@pytest.fixture
def client(m13_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = m13_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _seed_operational_basics(db: Session) -> dict:
    cat = Category(name="Electronics", is_active=True, action_source="UI")
    db.add(cat)
    db.flush()

    p1 = Product(
        stock_code="SKU-100",
        description="Widget Alpha",
        category_id=cat.id,
        current_unit_price=Decimal("100.00"),
        currency_code="INR",
        is_active=True,
        action_source="UI",
    )
    p2 = Product(
        stock_code="SKU-200",
        description="Widget Beta",
        category_id=cat.id,
        current_unit_price=Decimal("200.00"),
        currency_code="INR",
        is_active=True,
        action_source="UI",
    )
    db.add_all([p1, p2])
    db.flush()

    cust = Customer(
        customer_name="Acme Retail",
        billing_address="10 MG Road",
        city="Bengaluru",
        postal_code="560001",
        country="India",
        is_active=True,
        action_source="UI",
    )
    db.add(cust)
    db.flush()
    return {"cat": cat, "p1": p1, "p2": p2, "cust": cust}


def test_empty_operational_tables_return_safe_empty_responses(client: TestClient) -> None:
    r1 = client.get("/api/v1/intelligence/price-distribution")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["filters"]["source_origin"] == "operational"
    assert d1["filters"]["currency_code"] == "INR"
    assert d1["has_data"] is False
    assert d1["distribution"]["sample_count"] == 0

    r2 = client.get("/api/v1/intelligence/price-correlation")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["has_data"] is False
    assert d2["pearson_r"] is None
    assert d2["correlation_status"] == "insufficient_data"

    r3 = client.get("/api/v1/intelligence/revenue-contribution")
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["has_data"] is False
    assert Decimal(d3["summary"]["total_gross_revenue"]) == Decimal("0.00")


def test_filter_validation_returns_422(client: TestClient) -> None:
    r_price = client.get("/api/v1/intelligence/price-distribution?min_price=200&max_price=100")
    assert r_price.status_code == 422

    r_date = client.get("/api/v1/intelligence/revenue-contribution?start_date=2026-05-10&end_date=2026-05-01")
    assert r_date.status_code == 422


def test_distribution_invalid_price_exclusion_and_zero_variance_correlation(
    client: TestClient, m13_session_factory: sessionmaker
) -> None:
    with m13_session_factory() as db:
        seeded = _seed_operational_basics(db)
        tx = Transaction(
            invoice_number="INV-OP-1",
            customer_id=seeded["cust"].id,
            transaction_date=datetime(2026, 4, 1, 10, 0, 0),
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("700.00"),
            action_source="UI",
        )
        db.add(tx)
        db.flush()
        db.add_all(
            [
                # Two identical prices -> zero variance in price
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=seeded["p1"].id,
                    quantity=Decimal("2.0000"),
                    base_uom_quantity=Decimal("2.0000"),
                    unit_price=Decimal("100.00"),
                    line_total=Decimal("200.00"),
                ),
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=seeded["p1"].id,
                    quantity=Decimal("5.0000"),
                    base_uom_quantity=Decimal("5.0000"),
                    unit_price=Decimal("100.00"),
                    line_total=Decimal("500.00"),
                ),
                # Invalid zero price -> excluded from distribution & correlation
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=seeded["p1"].id,
                    quantity=Decimal("1.0000"),
                    base_uom_quantity=Decimal("1.0000"),
                    unit_price=Decimal("0.00"),
                    line_total=Decimal("0.00"),
                ),
            ]
        )
        db.commit()

    dist_resp = client.get("/api/v1/intelligence/price-distribution")
    assert dist_resp.status_code == 200
    dist = dist_resp.json()
    assert dist["distribution"]["sample_count"] == 2
    assert dist["distribution"]["excluded_invalid_price_count"] == 1
    assert Decimal(dist["distribution"]["median_price"]) == Decimal("100.00")

    corr_resp = client.get("/api/v1/intelligence/price-correlation")
    assert corr_resp.status_code == 200
    corr = corr_resp.json()
    assert corr["pearson_r"] is None
    assert corr["correlation_status"] == "zero_variance"
    assert "EXCL-04" in corr["disclaimer"]


def test_revenue_reconciliation_no_double_count_no_refund_subtraction_and_unallocated_cn(
    client: TestClient, m13_session_factory: sessionmaker
) -> None:
    with m13_session_factory() as db:
        seeded = _seed_operational_basics(db)
        p1, p2, cust = seeded["p1"], seeded["p2"], seeded["cust"]

        # Transaction + Invoice representing the SAME economic sale
        tx = Transaction(
            invoice_number="TX-100",
            customer_id=cust.id,
            transaction_date=datetime(2026, 4, 2, 12, 0, 0),
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("1400.00"),
            action_source="UI",
        )
        db.add(tx)
        db.flush()
        db.add_all(
            [
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=p1.id,
                    quantity=Decimal("10.0000"),
                    base_uom_quantity=Decimal("10.0000"),
                    unit_price=Decimal("100.00"),
                    line_total=Decimal("1000.00"),
                ),
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=p2.id,
                    quantity=Decimal("2.0000"),
                    base_uom_quantity=Decimal("2.0000"),
                    unit_price=Decimal("200.00"),
                    line_total=Decimal("400.00"),
                ),
            ]
        )

        inv = Invoice(
            invoice_number="INV-2026-000001",
            customer_id=cust.id,
            billing_snapshot={"name": "Acme"},
            currency_code="INR",
            invoice_date=date(2026, 4, 2),
            subtotal=Decimal("1400.00"),
            tax_rate=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            grand_total=Decimal("1400.00"),
            action_source="UI",
        )
        db.add(inv)
        db.flush()
        db.add(
            InvoiceItem(
                invoice_id=inv.id,
                product_id=p2.id,
                description="Widget Beta",
                quantity=Decimal("2.0000"),
                base_uom_quantity=Decimal("2.0000"),
                unit_price=Decimal("200.00"),
                line_total=Decimal("400.00"),
            )
        )

        # Completed Return on p1 (100.00) + linked CreditNote (must NOT double-subtract) + Refund (must NOT subtract)
        ret = Return(
            return_number="RET-1",
            sale_id=tx.id,
            invoice_id=inv.id,
            return_status="completed",
            total_refund_amount=Decimal("100.00"),
            completed_at=datetime(2026, 4, 3, 9, 0, 0),
            action_source="UI",
        )
        db.add(ret)
        db.flush()
        db.add(
            ReturnItem(
                return_id=ret.id,
                product_id=p1.id,
                quantity=Decimal("1.0000"),
                base_uom_quantity=Decimal("1.0000"),
                unit_price=Decimal("100.00"),
                line_refund=Decimal("100.00"),
                return_classification="excess_stock",
                disposition="restock",
                reason="Over-ordered",
            )
        )
        cn_linked = CreditNote(
            credit_note_number="CN-1",
            invoice_id=inv.id,
            return_id=ret.id,
            amount=Decimal("100.00"),
            reason="Linked to return",
            action_source="UI",
        )
        # Unallocated invoice-level CreditNote (return_id=None) affecting inv (which has p2)
        cn_unallocated = CreditNote(
            credit_note_number="CN-2",
            invoice_id=inv.id,
            return_id=None,
            amount=Decimal("50.00"),
            reason="Goodwill invoice adjustment",
            action_source="UI",
        )
        db.add_all([cn_linked, cn_unallocated])
        db.flush()
        db.add(
            Refund(
                refund_number="REF-1",
                idempotency_key="ref-key-1",
                invoice_id=inv.id,
                credit_note_id=cn_linked.id,
                amount=Decimal("100.00"),
                refund_method="bank_transfer",
                refund_status="completed",
                refunded_at=datetime(2026, 4, 4, 10, 0, 0),
                action_source="UI",
            )
        )
        db.commit()

    resp = client.get("/api/v1/intelligence/revenue-contribution")
    assert resp.status_code == 200
    data = resp.json()
    summary = data["summary"]
    # Gross = 1000 + 400 = 1400 (InvoiceItem NOT double counted)
    assert Decimal(summary["total_gross_revenue"]) == Decimal("1400.00")
    # Allocated return deduction = 100 (linked CN NOT double subtracted, Refund NOT subtracted)
    assert Decimal(summary["total_allocated_return_deductions"]) == Decimal("100.00")
    assert Decimal(summary["total_unallocated_credit_notes"]) == Decimal("50.00")
    assert Decimal(summary["total_net_revenue"]) == Decimal("1250.00")

    by_sku = {row["stock_code"]: row for row in data["sku_revenues"]}
    assert by_sku["SKU-100"]["net_revenue_status"] == "reconciled"
    assert Decimal(by_sku["SKU-100"]["net_revenue"]) == Decimal("900.00")
    # SKU-200 is on the invoice with unallocated CN-2 -> never arbitrarily allocated!
    assert by_sku["SKU-200"]["net_revenue_status"] == "partially_reconciled"
    assert by_sku["SKU-200"]["net_revenue"] is None
    assert Decimal(by_sku["SKU-200"]["cumulative_pareto_pct"]) == Decimal("100.00")


def test_po_cost_comparison_and_missing_procurement(
    client: TestClient, m13_session_factory: sessionmaker
) -> None:
    with m13_session_factory() as db:
        seeded = _seed_operational_basics(db)
        p1, p2, cust = seeded["p1"], seeded["p2"], seeded["cust"]

        sup = Supplier(supplier_name="Best Supply", lead_time_days=5, action_source="UI")
        db.add(sup)
        db.flush()
        po = PurchaseOrder(
            po_number="PO-1",
            supplier_id=sup.id,
            order_status="approved",
            order_date=date(2026, 3, 20),
            total_cost=Decimal("600.00"),
        )
        db.add(po)
        db.flush()
        db.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                supplier_id=sup.id,
                product_id=p1.id,
                ordered_quantity=Decimal("10.0000"),
                base_uom_ordered_quantity=Decimal("10.0000"),
                unit_cost=Decimal("60.00"),
                line_total=Decimal("600.00"),
            )
        )

        tx = Transaction(
            invoice_number="TX-200",
            customer_id=cust.id,
            transaction_date=datetime(2026, 4, 5, 11, 0, 0),
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("800.00"),
            action_source="UI",
        )
        db.add(tx)
        db.flush()
        db.add_all(
            [
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=p1.id,
                    quantity=Decimal("2.0000"),
                    base_uom_quantity=Decimal("2.0000"),
                    unit_price=Decimal("100.00"),
                    line_total=Decimal("200.00"),
                ),
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=p2.id,
                    quantity=Decimal("4.0000"),
                    base_uom_quantity=Decimal("4.0000"),
                    unit_price=Decimal("150.00"),
                    line_total=Decimal("600.00"),
                ),
            ]
        )
        db.commit()

    resp = client.get("/api/v1/intelligence/price-correlation")
    assert resp.status_code == 200
    comp = {r["stock_code"]: r for r in resp.json()["comparative_pricing"]}
    assert Decimal(comp["SKU-100"]["latest_po_unit_cost"]) == Decimal("60.00")
    assert Decimal(comp["SKU-100"]["realized_margin_vs_po_pct"]) == Decimal("40.00")
    assert comp["SKU-200"]["latest_po_unit_cost"] is None


def test_anomaly_thresholds_and_read_only_behavior(
    client: TestClient, m13_session_factory: sessionmaker
) -> None:
    with m13_session_factory() as db:
        seeded = _seed_operational_basics(db)
        p1, cust = seeded["p1"], seeded["cust"]

        db.add(
            AnomalyEvent(
                product_id=p1.id,
                anomaly_type="procurement_variance",
                detection_method="deterministic_rule",
                severity="HIGH",
                detection_date=date(2026, 4, 1),
                observed_value=Decimal("135.0000"),
                expected_baseline=Decimal("100.0000"),
                details={"note": "vendor spike"},
            )
        )
        tx = Transaction(
            invoice_number="TX-300",
            customer_id=cust.id,
            transaction_date=datetime(2026, 4, 6, 15, 0, 0),
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("600.00"),
            action_source="UI",
        )
        db.add(tx)
        db.flush()
        db.add(
            TransactionItem(
                transaction_id=tx.id,
                product_id=p1.id,
                quantity=Decimal("60.0000"),
                base_uom_quantity=Decimal("60.0000"),
                unit_price=Decimal("10.00"),  # >25% deviation from 100.00 catalog & bulk qty >= 50
                line_total=Decimal("600.00"),
            )
        )
        db.commit()

    resp = client.get("/api/v1/intelligence/price-distribution")
    assert resp.status_code == 200
    indicators = resp.json()["anomaly_indicators"]
    types = {ind["indicator_type"] for ind in indicators}
    assert "catalog_price_deviation" in types
    assert "m15_anomaly_context" in types
    assert all(ind["read_only"] is True for ind in indicators)

    # Confirm zero writes to anomaly_events or alerts
    with m13_session_factory() as db:
        assert db.execute(select(func.count()).select_from(AnomalyEvent)).scalar_one() == 1
        assert db.execute(select(func.count()).select_from(Alert)).scalar_one() == 0


def test_uci_classification_and_gbp_inr_isolation(m13_session_factory: sessionmaker) -> None:
    uci_df = pd.DataFrame(
        [
            {
                "invoice_number": "536365",
                "transaction_date": date(2010, 12, 1),
                "country": "United Kingdom",
                "transaction_type": "standard",
                "product_id": None,
                "stock_code": "85123A",
                "description": "WHITE HANGING HEART",
                "category_id": None,
                "category_name": None,
                "qty_scaled": 10 * FIXED_POINT_SCALE,
                "amount_scaled": 25 * FIXED_POINT_SCALE,  # 2.50 GBP each
                "currency_code": "GBP",
                "status": "completed",
            },
            {
                "invoice_number": "C536366",
                "transaction_date": date(2010, 12, 1),
                "country": "United Kingdom",
                "transaction_type": "cancellation",
                "product_id": None,
                "stock_code": "85123A",
                "description": "WHITE HANGING HEART",
                "category_id": None,
                "category_name": None,
                "qty_scaled": -2 * FIXED_POINT_SCALE,
                "amount_scaled": -5 * FIXED_POINT_SCALE,
                "currency_code": "GBP",
                "status": "completed",
            },
            {
                "invoice_number": "536367",
                "transaction_date": date(2010, 12, 2),
                "country": "United Kingdom",
                "transaction_type": "return",
                "product_id": None,
                "stock_code": "85123A",
                "description": "WHITE HANGING HEART",
                "category_id": None,
                "category_name": None,
                "qty_scaled": -1 * FIXED_POINT_SCALE,
                "amount_scaled": int(-2.5 * FIXED_POINT_SCALE),
                "currency_code": "GBP",
                "status": "completed",
            },
        ]
    )
    repo = HybridAnalyticsRepository(uci_override_df=uci_df)
    svc = PriceRevenueService(repo=repo)

    with m13_session_factory() as db:
        uci_rev = svc.get_revenue_contribution(db=db, source_origin="uci_historical")
        assert uci_rev.filters.currency_code == "GBP"
        assert uci_rev.summary.total_gross_revenue == Decimal("25.00")
        assert uci_rev.summary.total_allocated_return_deductions == Decimal("2.50")
        assert uci_rev.summary.total_cancellation_amount == Decimal("5.00")
        # Net = Gross (25.00) - Returns (2.50); cancellations tracked separately
        assert uci_rev.summary.total_net_revenue == Decimal("22.50")

        # Operational remains isolated in INR (empty here)
        op_rev = svc.get_revenue_contribution(db=db, source_origin="operational")
        assert op_rev.filters.currency_code == "INR"
        assert op_rev.has_data is False
