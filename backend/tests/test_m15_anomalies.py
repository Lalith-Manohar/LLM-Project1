"""Focused backend tests for NEXORA M15 — Anomaly Detection."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.categories import get_audit_service
from app.db.session import get_db
from app.main import app
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.monitoring import Alert, AnomalyEvent
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderReceipt,
    PurchaseOrderReceiptItem,
)
from app.models.returns import Return, ReturnItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.transaction import Transaction, TransactionItem
from tests.test_m13_price_revenue import m13_session_factory  # noqa: F401
from tests.test_m17_finance import m17_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m15_session_factory(m13_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    """Extend m13_session_factory with supplier_products and alerts columns needed by M15."""
    with m13_session_factory() as db:
        db.execute(text("DROP TABLE IF EXISTS alerts"))
        db.execute(
            text(
                """
                CREATE TABLE alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER,
                    anomaly_event_id INTEGER,
                    purchase_order_id INTEGER,
                    source_module VARCHAR(32) NOT NULL,
                    alert_type VARCHAR(64) NOT NULL,
                    severity VARCHAR(16) NOT NULL,
                    dedup_key VARCHAR(160),
                    title VARCHAR(150) NOT NULL,
                    message TEXT NOT NULL,
                    alert_status VARCHAR(16) NOT NULL DEFAULT 'active',
                    active_dedup_key VARCHAR(160),
                    created_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    acknowledged_workspace VARCHAR(32),
                    acknowledged_operator_ref VARCHAR(64),
                    resolved_workspace VARCHAR(32),
                    resolved_operator_ref VARCHAR(64),
                    acknowledged_at DATETIME,
                    resolved_at DATETIME,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(text("DROP TABLE IF EXISTS inventory_movements"))
        db.execute(
            text(
                """
                CREATE TABLE inventory_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    movement_type VARCHAR(32) NOT NULL,
                    quantity_delta NUMERIC(14,4) NOT NULL,
                    previous_quantity NUMERIC(14,4) NOT NULL,
                    resulting_quantity NUMERIC(14,4) NOT NULL,
                    reference_type VARCHAR(32),
                    reference_id INTEGER,
                    reason VARCHAR(255),
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(text("DROP TABLE IF EXISTS supplier_products"))
        db.execute(
            text(
                """
                CREATE TABLE supplier_products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    supplier_product_code VARCHAR(64),
                    purchase_price NUMERIC(10,2) NOT NULL,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    lead_time_days INTEGER,
                    minimum_order_quantity NUMERIC(14,4) NOT NULL DEFAULT 1.0000,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    is_preferred BOOLEAN NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    effective_to DATETIME,
                    active_supplier_id INTEGER,
                    active_product_id INTEGER,
                    active_preferred_product_id INTEGER,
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
                CREATE TABLE IF NOT EXISTS purchase_order_receipts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_id INTEGER NOT NULL,
                    receipt_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                    notes VARCHAR(255),
                    received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
                CREATE TABLE IF NOT EXISTS purchase_order_receipt_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_id INTEGER NOT NULL,
                    receipt_id INTEGER NOT NULL,
                    purchase_order_item_id INTEGER NOT NULL,
                    quantity_received NUMERIC(14,4) NOT NULL,
                    base_uom_quantity_received NUMERIC(14,4) NOT NULL
                )
                """
            )
        )
        db.commit()
    return m13_session_factory


@pytest.fixture
def client(m15_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = m15_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with LegacyAuthorizedTestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_empty_scan_and_history(client: TestClient) -> None:
    scan = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": "2026-05-10"})
    assert scan.status_code == 200
    body = scan.json()
    assert body["detected_count"] == 0
    assert body["created_count"] == 0

    hist = client.get("/api/v1/intelligence/anomalies")
    assert hist.status_code == 200
    assert hist.json()["total"] == 0

    bad_hist = client.get("/api/v1/intelligence/anomalies?start_date=2026-05-10&end_date=2026-05-01")
    assert bad_hist.status_code == 422


def test_bounded_config_update_reset_and_audit(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    get_res = client.get("/api/v1/settings/anomalies")
    assert get_res.status_code == 200
    assert get_res.json()["anomaly_rolling_window_days"] == 30

    # Out-of-bounds rejected with 422
    bad_put = client.put("/api/v1/settings/anomalies", json={"anomaly_rolling_window_days": 3})
    assert bad_put.status_code == 422

    # Valid update with workspace + Tier 1 audit
    put_res = client.put(
        "/api/v1/settings/anomalies",
        json={"anomaly_rolling_window_days": 14, "anomaly_z_threshold": "3.00"},
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)", "X-Operator-Ref": "mgr-1"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["anomaly_rolling_window_days"] == 14

    reset_res = client.post(
        "/api/v1/settings/anomalies/reset",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["anomaly_rolling_window_days"] == 30

    with m15_session_factory() as db:
        actions = db.execute(select(AuditLog.action)).scalars().all()
        assert "M15_CONFIG_UPDATED" in actions
        assert "M15_CONFIG_RESET" in actions


def test_demand_spike_drop_bulk_exclusion_censored_and_std_zero_guards(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 10)
    with m15_session_factory() as db:
        cust = Customer(
            customer_name="Acme",
            billing_address="10 Main",
            city="Mumbai",
            postal_code="400001",
            country="India",
            action_source="UI",
        )
        p_spike = Product(
            stock_code="SPK-1",
            description="Spike SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        p_bulk = Product(
            stock_code="BLK-1",
            description="Bulk SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        p_intro = Product(
            stock_code="INT-1",
            description="Intro SKU",
            lifecycle_stage="Introduction",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        db.add_all([cust, p_spike, p_bulk, p_intro])
        db.flush()

        # 5 identical baseline days (std == 0 guard!) for SPK-1, BLK-1, INT-1
        for i in range(1, 6):
            d = scan_day - timedelta(days=i)
            tx = Transaction(
                invoice_number=f"TX-B-{i}",
                customer_id=cust.id,
                transaction_date=datetime.combine(d, datetime.min.time()),
                transaction_type="standard",
                source_origin="operational",
                total_amount=Decimal("100.00"),
                action_source="UI",
            )
            db.add(tx)
            db.flush()
            for prod in (p_spike, p_bulk, p_intro):
                db.add(
                    TransactionItem(
                        transaction_id=tx.id,
                        product_id=prod.id,
                        quantity=Decimal("10.0000"),
                        base_uom_quantity=Decimal("10.0000"),
                        unit_price=Decimal("10.00"),
                        line_total=Decimal("100.00"),
                    )
                )

        # On scan_day: SPK-1 has genuine spike (50 units vs 10 baseline)
        tx_spike = Transaction(
            invoice_number="TX-SPK",
            customer_id=cust.id,
            transaction_date=datetime.combine(scan_day, datetime.min.time()),
            transaction_type="standard",
            source_origin="operational",
            total_amount=Decimal("5000.00"),
            action_source="UI",
        )
        db.add(tx_spike)
        db.flush()
        db.add(
            TransactionItem(
                transaction_id=tx_spike.id,
                product_id=p_spike.id,
                quantity=Decimal("50.0000"),
                base_uom_quantity=Decimal("50.0000"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("5000.00"),
            )
        )

        # On scan_day: BLK-1 has one_time_bulk order (must NOT trigger demand_spike)
        ord_bulk = Order(
            order_number="ORD-BLK-1",
            customer_id=cust.id,
            order_status="confirmed",
            order_demand_type="one_time_bulk",
            requested_delivery_date=scan_day,
            action_source="UI",
        )
        db.add(ord_bulk)
        db.flush()
        db.add(
            OrderItem(
                order_id=ord_bulk.id,
                product_id=p_bulk.id,
                quantity=Decimal("100.0000"),
                base_uom_quantity=Decimal("100.0000"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("10000.00"),
            )
        )
        db.commit()

    res = client.post(
        "/api/v1/intelligence/anomalies/scan",
        json={"scan_date": scan_day.isoformat()},
    )
    assert res.status_code == 200
    events = res.json()["events"]
    spike_skus = {e["stock_code"] for e in events if e["anomaly_type"] == "demand_spike"}
    drop_skus = {e["stock_code"] for e in events if e["anomaly_type"] == "demand_drop"}
    assert "SPK-1" in spike_skus
    assert "BLK-1" not in spike_skus
    assert "INT-1" not in drop_skus  # Introduction SKU skipped for demand_drop


def test_returns_cancellations_inventory_procurement_idempotency_and_alert_suppression(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 11)
    with m15_session_factory() as db:
        cust = Customer(
            customer_name="Beta",
            billing_address="20 Road",
            city="Pune",
            postal_code="411001",
            country="India",
            action_source="UI",
        )
        prod = Product(
            stock_code="OPS-1",
            description="Ops SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        sup = Supplier(supplier_name="Sup One", lead_time_days=5, action_source="UI")
        db.add_all([cust, prod, sup])
        db.flush()

        # Inventory integrity breach (reserved > current)
        db.add(
            Inventory(
                product_id=prod.id,
                current_quantity=Decimal("5.0000"),
                reserved_quantity=Decimal("8.0000"),
            )
        )

        # Return surge (3 units returned on scan_day)
        ret = Return(
            return_number="RET-M15-1",
            order_id=None,
            sale_id=None,
            invoice_id=None,
            return_status="completed",
            total_refund_amount=Decimal("300.00"),
            completed_at=datetime.combine(scan_day, datetime.min.time()),
            created_at=datetime.combine(scan_day, datetime.min.time()),
            action_source="UI",
        )
        # Need order_id or sale_id or invoice_id non-null for Return chk_ret_parent_present; create Order
        ord_orig = Order(
            order_number="ORD-ORIG",
            customer_id=cust.id,
            order_status="fulfilled",
            action_source="UI",
        )
        db.add(ord_orig)
        db.flush()
        ret.order_id = ord_orig.id
        db.add(ret)
        db.flush()
        db.add(
            ReturnItem(
                return_id=ret.id,
                product_id=prod.id,
                quantity=Decimal("3.0000"),
                base_uom_quantity=Decimal("3.0000"),
                unit_price=Decimal("100.00"),
                line_refund=Decimal("300.00"),
                return_classification="defective",
                disposition="damaged",
                reason="Damaged in transit",
            )
        )

        # Store-wide cancellation surge (3 cancelled orders on scan_day)
        for idx in range(3):
            db.add(
                Order(
                    order_number=f"ORD-CAN-{idx}",
                    customer_id=cust.id,
                    order_status="cancelled",
                    created_at=datetime.combine(scan_day, datetime.min.time()),
                    action_source="UI",
                )
            )

        # Procurement variance (PO unit_cost 150 vs supplier_product purchase_price 100 = 50% variance)
        db.add(
            SupplierProduct(
                supplier_id=sup.id,
                product_id=prod.id,
                purchase_price=Decimal("100.00"),
                is_active=True,
                action_source="UI",
            )
        )
        po = PurchaseOrder(
            po_number="PO-M15-1",
            supplier_id=sup.id,
            order_status="submitted",
            order_date=scan_day,
            total_cost=Decimal("1500.00"),
            split_review_flagged=True,
        )
        db.add(po)
        db.flush()
        db.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                supplier_id=sup.id,
                product_id=prod.id,
                ordered_quantity=Decimal("10.0000"),
                base_uom_ordered_quantity=Decimal("10.0000"),
                unit_cost=Decimal("150.00"),
                line_total=Decimal("1500.00"),
            )
        )
        db.commit()

    # First scan creates events + alerts
    s1 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s1.status_code == 200
    b1 = s1.json()
    types = {e["anomaly_type"] for e in b1["events"]}
    assert {"inventory_integrity", "return_surge", "cancellation_surge", "procurement_variance"} <= types
    assert b1["created_count"] >= 4
    assert b1["alerts_created_count"] >= 4

    # Second scan on same date is idempotent & suppresses duplicate active alerts
    s2 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s2.status_code == 200
    b2 = s2.json()
    assert b2["created_count"] == 0
    assert b2["deduplicated_count"] == b1["detected_count"]
    assert b2["alerts_created_count"] == 0
    assert b2["alerts_suppressed_count"] >= 4

    # Verify history filtering
    hist = client.get("/api/v1/intelligence/anomalies?anomaly_type=procurement_variance")
    assert hist.status_code == 200
    assert hist.json()["total"] >= 1


def test_positive_demand_drop_and_censored_demand_skip(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 12)
    with m15_session_factory() as db:
        cust = Customer(
            customer_name="Gamma",
            billing_address="30 Road",
            city="Delhi",
            postal_code="110001",
            country="India",
            action_source="UI",
        )
        p_drop = Product(
            stock_code="DRP-1",
            description="Drop SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        p_cens = Product(
            stock_code="CNS-1",
            description="Censored SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        db.add_all([cust, p_drop, p_cens])
        db.flush()

        for i in range(1, 6):
            d = scan_day - timedelta(days=i)
            tx = Transaction(
                invoice_number=f"TX-DRP-{i}",
                customer_id=cust.id,
                transaction_date=datetime.combine(d, datetime.min.time()),
                transaction_type="standard",
                source_origin="operational",
                total_amount=Decimal("200.00"),
                action_source="UI",
            )
            db.add(tx)
            db.flush()
            for prod in (p_drop, p_cens):
                db.add(
                    TransactionItem(
                        transaction_id=tx.id,
                        product_id=prod.id,
                        quantity=Decimal("20.0000"),
                        base_uom_quantity=Decimal("20.0000"),
                        unit_price=Decimal("10.00"),
                        line_total=Decimal("200.00"),
                    )
                )

        # On scan_day: p_cens has is_censored_demand=True; p_drop has 0 sales
        ord_c = Order(
            order_number="ORD-CENS-1",
            customer_id=cust.id,
            order_status="confirmed",
            is_censored_demand=True,
            requested_delivery_date=scan_day,
            created_at=datetime.combine(scan_day, datetime.min.time()),
            action_source="UI",
        )
        db.add(ord_c)
        db.flush()
        db.add(
            OrderItem(
                order_id=ord_c.id,
                product_id=p_cens.id,
                quantity=Decimal("1.0000"),
                base_uom_quantity=Decimal("1.0000"),
                unit_price=Decimal("10.00"),
                line_total=Decimal("10.00"),
            )
        )
        db.commit()

    res = client.post(
        "/api/v1/intelligence/anomalies/scan",
        json={"scan_date": scan_day.isoformat()},
    )
    assert res.status_code == 200
    drop_skus = {e["stock_code"] for e in res.json()["events"] if e["anomaly_type"] == "demand_drop"}
    assert "DRP-1" in drop_skus
    assert "CNS-1" not in drop_skus


def test_rapid_depletion_from_sale_and_damaged_outflows(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 13)
    with m15_session_factory() as db:
        prod = Product(
            stock_code="DEP-1",
            description="Depleting SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("50.00"),
            is_active=True,
            action_source="UI",
        )
        db.add(prod)
        db.flush()
        db.add(
            Inventory(
                product_id=prod.id,
                current_quantity=Decimal("10.0000"),
                reserved_quantity=Decimal("0.0000"),
            )
        )
        db.add_all(
            [
                InventoryMovement(
                    product_id=prod.id,
                    movement_type="sale_fulfillment",
                    quantity_delta=Decimal("-6.0000"),
                    previous_quantity=Decimal("18.0000"),
                    resulting_quantity=Decimal("12.0000"),
                    created_at=datetime.combine(scan_day, datetime.min.time()),
                    action_source="UI",
                ),
                InventoryMovement(
                    product_id=prod.id,
                    movement_type="damaged",
                    quantity_delta=Decimal("-2.0000"),
                    previous_quantity=Decimal("12.0000"),
                    resulting_quantity=Decimal("10.0000"),
                    created_at=datetime.combine(scan_day, datetime.min.time()),
                    action_source="UI",
                ),
            ]
        )
        db.commit()

    res = client.post(
        "/api/v1/intelligence/anomalies/scan",
        json={"scan_date": scan_day.isoformat()},
    )
    assert res.status_code == 200
    dep_events = [e for e in res.json()["events"] if e["anomaly_type"] == "rapid_depletion"]
    assert len(dep_events) == 1
    assert Decimal(dep_events[0]["observed_value"]) == Decimal("8.0000")


def test_procurement_lead_time_slippage_and_unapproved_supplier_substitution(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 14)
    with m15_session_factory() as db:
        prod = Product(
            stock_code="PRC-1",
            description="Procured SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("200.00"),
            is_active=True,
            action_source="UI",
        )
        sup_pref = Supplier(supplier_name="Preferred Vendor", lead_time_days=3, action_source="UI")
        sup_other = Supplier(supplier_name="Other Vendor", lead_time_days=5, action_source="UI")
        db.add_all([prod, sup_pref, sup_other])
        db.flush()

        # Active preferred supplier mapping exists for sup_pref
        db.add(
            SupplierProduct(
                supplier_id=sup_pref.id,
                product_id=prod.id,
                purchase_price=Decimal("100.00"),
                is_preferred=True,
                is_active=True,
                action_source="UI",
            )
        )
        # PO placed on scan_day with sup_other (substitution) AND expected_delivery_date earlier than receipt
        po = PurchaseOrder(
            po_number="PO-SUB-1",
            supplier_id=sup_other.id,
            order_status="received",
            order_date=scan_day,
            expected_delivery_date=scan_day - timedelta(days=3),
            total_cost=Decimal("1000.00"),
        )
        db.add(po)
        db.flush()
        poi = PurchaseOrderItem(
            purchase_order_id=po.id,
            supplier_id=sup_other.id,
            product_id=prod.id,
            ordered_quantity=Decimal("10.0000"),
            received_quantity=Decimal("10.0000"),
            base_uom_ordered_quantity=Decimal("10.0000"),
            base_uom_received_quantity=Decimal("10.0000"),
            unit_cost=Decimal("100.00"),
            line_total=Decimal("1000.00"),
        )
        db.add(poi)
        db.flush()
        rec = PurchaseOrderReceipt(
            purchase_order_id=po.id,
            receipt_number="REC-SLIP-1",
            idempotency_key="rec-slip-1",
            received_at=datetime.combine(scan_day, datetime.min.time()),
            action_source="UI",
        )
        db.add(rec)
        db.flush()
        db.add(
            PurchaseOrderReceiptItem(
                purchase_order_id=po.id,
                receipt_id=rec.id,
                purchase_order_item_id=poi.id,
                quantity_received=Decimal("10.0000"),
                base_uom_quantity_received=Decimal("10.0000"),
            )
        )
        db.commit()

    res = client.post(
        "/api/v1/intelligence/anomalies/scan",
        json={"scan_date": scan_day.isoformat()},
    )
    assert res.status_code == 200
    proc_events = [e for e in res.json()["events"] if e["anomaly_type"] == "procurement_variance"]
    reasons = {e["details"].get("reason") for e in proc_events}
    assert "unapproved_supplier_substitution" in reasons
    assert "lead_time_slippage" in reasons


def test_historical_anomaly_events_immutable_across_config_updates(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 15)
    with m15_session_factory() as db:
        prod = Product(
            stock_code="IMM-1",
            description="Immutable SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("50.00"),
            is_active=True,
            action_source="UI",
        )
        db.add(prod)
        db.flush()
        db.add(
            Inventory(
                product_id=prod.id,
                current_quantity=Decimal("2.0000"),
                reserved_quantity=Decimal("5.0000"),
            )
        )
        db.commit()

    s1 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s1.status_code == 200
    orig_ev = s1.json()["events"][0]
    orig_snapshot = orig_ev["applied_thresholds_snapshot"]

    # Update and reset config
    u = client.put(
        "/api/v1/settings/anomalies",
        json={"anomaly_rolling_window_days": 10, "anomaly_z_threshold": "4.00"},
    )
    assert u.status_code == 200

    hist = client.get("/api/v1/intelligence/anomalies").json()["items"]
    matched = [item for item in hist if item["id"] == orig_ev["id"]][0]
    assert matched["applied_thresholds_snapshot"] == orig_snapshot
    assert matched["severity"] == orig_ev["severity"]
