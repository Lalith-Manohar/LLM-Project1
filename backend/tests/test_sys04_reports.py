"""Focused backend tests for NEXORA SYS-04 — Reports & Export."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime
from decimal import Decimal
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.customer import Customer
from app.models.demo_user import DemoUser
from app.models.finance import Invoice
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.models.returns import Return
from app.models.shipping import Shipment
from app.models.supplier import Supplier
from app.models.transaction import Transaction, TransactionItem
from app.services.report_service import sanitize_csv_cell
from tests.test_m15_anomalies import m15_session_factory  # noqa: F401
from tests.test_m13_price_revenue import m13_session_factory  # noqa: F401
from tests.test_m17_finance import m17_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def sys04_session_factory(m15_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    with m15_session_factory() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS model_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_version VARCHAR(64) NOT NULL,
                    horizon_days INTEGER NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS forecasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    model_run_id INTEGER NOT NULL,
                    forecast_date DATE NOT NULL,
                    horizon_days INTEGER NOT NULL,
                    predicted_quantity NUMERIC(14,4) NOT NULL,
                    status_flag VARCHAR(32) NOT NULL DEFAULT 'normal',
                    action_source VARCHAR(16) NOT NULL DEFAULT 'API',
                    selected_workspace VARCHAR(32),
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS shipments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shipment_number VARCHAR(64) NOT NULL UNIQUE,
                    order_id INTEGER NOT NULL,
                    order_fulfillment_id INTEGER,
                    invoice_id INTEGER,
                    shipping_address TEXT NOT NULL,
                    delivery_method VARCHAR(50) NOT NULL DEFAULT 'Standard Delivery',
                    shipping_status VARCHAR(24) NOT NULL DEFAULT 'pending',
                    internal_tracking_ref VARCHAR(100),
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.commit()
    DemoUser.__table__.create(bind=m15_session_factory.kw["bind"], checkfirst=True)
    return m15_session_factory


@pytest.fixture
def client(sys04_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = sys04_session_factory()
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


def _seed_report_data(db: Session) -> None:
    db.add_all(
        [
            DemoUser(
                user_key="demo_store_manager",
                display_name="Store Manager (Admin)",
                access_level="store_manager",
                assigned_workspace="store_manager",
                is_active=True,
            ),
            DemoUser(
                user_key="demo_inventory_staff",
                display_name="Inventory Staff",
                access_level="inventory_staff",
                assigned_workspace="inventory_staff",
                is_active=True,
            ),
            DemoUser(
                user_key="demo_purchase_manager",
                display_name="Purchase Manager",
                access_level="purchase_manager",
                assigned_workspace="purchase_manager",
                is_active=True,
            ),
            DemoUser(
                user_key="demo_finance_staff",
                display_name="Finance Staff",
                access_level="finance_staff",
                assigned_workspace="finance_staff",
                is_active=True,
            ),
        ]
    )
    cust = Customer(
        customer_name="Acme Corp",
        billing_address="10 MG Road",
        city="Bengaluru",
        postal_code="560001",
        country="India",
        action_source="UI",
    )
    prod = Product(
        stock_code="RPT-1",
        description="=CMD('calc')",  # Formula injection test payload!
        lifecycle_stage="Maturity",
        current_unit_price=Decimal("100.00"),
        is_active=True,
        action_source="UI",
    )
    sup = Supplier(supplier_name="Vendor A", lead_time_days=5, action_source="UI")
    db.add_all([cust, prod, sup])
    db.flush()

    db.add(
        Inventory(
            product_id=prod.id,
            current_quantity=Decimal("25.0000"),
            reserved_quantity=Decimal("5.0000"),
            minimum_stock=Decimal("10.0000"),
        )
    )
    tx = Transaction(
        invoice_number="TX-RPT-1",
        customer_id=cust.id,
        transaction_date=datetime(2026, 5, 1, 10, 0, 0),
        transaction_type="standard",
        source_origin="operational",
        total_amount=Decimal("500.00"),
        action_source="UI",
    )
    db.add(tx)
    db.flush()
    db.add(
        TransactionItem(
            transaction_id=tx.id,
            product_id=prod.id,
            quantity=Decimal("5.0000"),
            base_uom_quantity=Decimal("5.0000"),
            unit_price=Decimal("100.00"),
            line_total=Decimal("500.00"),
        )
    )
    db.add(
        PurchaseOrder(
            po_number="PO-RPT-1",
            supplier_id=sup.id,
            order_status="approved",
            order_date=date(2026, 5, 2),
            total_cost=Decimal("300.00"),
        )
    )
    ord_obj = Order(
        order_number="ORD-RPT-1",
        customer_id=cust.id,
        order_status="fulfilled",
        action_source="UI",
    )
    db.add(ord_obj)
    db.flush()
    db.add(
        Return(
            return_number="RET-RPT-1",
            order_id=ord_obj.id,
            return_status="completed",
            total_refund_amount=Decimal("100.00"),
            completed_at=datetime(2026, 5, 3, 12, 0, 0),
            action_source="UI",
        )
    )
    db.add(
        Invoice(
            invoice_number="INV-2026-000010",
            customer_id=cust.id,
            billing_snapshot={"name": "Acme"},
            invoice_date=date(2026, 5, 2),
            subtotal=Decimal("500.00"),
            tax_rate=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            grand_total=Decimal("500.00"),
            action_source="UI",
        )
    )
    db.add(
        Shipment(
            shipment_number="SHP-RPT-1",
            order_id=ord_obj.id,
            shipping_address="10 MG Road",
            shipping_status="dispatched",
            action_source="UI",
        )
    )
    db.add(
        AuditLog(
            module="SYS-01",
            action="TEST_EVENT",
            entity_type="test",
            entity_id="1",
            outcome="SUCCESS",
            audit_tier="TIER_1_FAIL_CLOSED",
            action_source="API",
            correlation_id="corr-seed-1",
            after_values={"api_key": "secret-123", "safe_field": "ok"},
        )
    )
    db.commit()


def test_workspace_permissions_validation_and_empty_forecasts(
    client: TestClient, sys04_session_factory: sessionmaker
) -> None:
    with sys04_session_factory() as db:
        _seed_report_data(db)

    # 403 for unauthorized report_type
    r403 = client.get(
        "/api/v1/reports?report_type=audit",
        headers={
            "X-NEXORA-Workspace": "Finance Staff",
            "X-NEXORA-Demo-User": "demo_finance_staff",
        },
    )
    assert r403.status_code == 403

    # 422 for invalid report_type and invalid date range
    sm_headers = {
        "X-NEXORA-Workspace": "Store Manager (Admin)",
        "X-NEXORA-Demo-User": "demo_store_manager",
    }
    assert client.get("/api/v1/reports?report_type=unknown", headers=sm_headers).status_code == 422
    assert (
        client.get(
            "/api/v1/reports?report_type=sales&start_date=2026-05-10&end_date=2026-05-01",
            headers=sm_headers,
        ).status_code
        == 422
    )

    # Empty forecast report works cleanly
    fc = client.get(
        "/api/v1/reports?report_type=forecasts",
        headers={
            "X-NEXORA-Workspace": "Purchase Manager",
            "X-NEXORA-Demo-User": "demo_purchase_manager",
        },
    )
    assert fc.status_code == 200
    assert fc.json()["total"] == 0
    assert fc.json()["items"] == []


def test_report_previews_across_domains(
    client: TestClient, sys04_session_factory: sessionmaker
) -> None:
    with sys04_session_factory() as db:
        _seed_report_data(db)

    for rtype in ("sales", "inventory", "procurement", "returns", "finance", "shipping"):
        res = client.get(
            f"/api/v1/reports?report_type={rtype}&limit=10&offset=0",
            headers={
                "X-NEXORA-Workspace": "Store Manager (Admin)",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["report_type"] == rtype
        assert body["total"] == 1
        assert len(body["items"]) == 1

    inv_item = client.get(
        "/api/v1/reports?report_type=inventory",
        headers={
            "X-NEXORA-Workspace": "Inventory Staff",
            "X-NEXORA-Demo-User": "demo_inventory_staff",
        },
    ).json()["items"][0]
    assert Decimal(inv_item["available_quantity"]) == Decimal("20.0000")


def test_csv_formula_neutralization_json_export_row_limits_redaction_and_audit(
    client: TestClient, sys04_session_factory: sessionmaker
) -> None:
    assert sanitize_csv_cell("=CMD('x')") == "'=CMD('x')"
    assert sanitize_csv_cell(Decimal("-12.50")) == "-12.50"

    with sys04_session_factory() as db:
        _seed_report_data(db)

    # Row limit overflow -> 422
    r422 = client.get(
        "/api/v1/reports/export?report_type=inventory&format=csv&max_rows=5001",
        headers={
            "X-NEXORA-Workspace": "Store Manager (Admin)",
            "X-NEXORA-Demo-User": "demo_store_manager",
        },
    )
    assert r422.status_code == 422

    # CSV export neutralizes =CMD('calc')
    csv_res = client.get(
        "/api/v1/reports/export?report_type=inventory&format=csv",
        headers={
            "X-NEXORA-Workspace": "Inventory Staff",
            "X-NEXORA-Demo-User": "demo_inventory_staff",
            "X-Operator-Ref": "inv-1",
            "X-Correlation-ID": "corr-exp-csv",
        },
    )
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "'=CMD('calc')" in csv_res.text

    # JSON export of audit redacts api_key
    json_res = client.get(
        "/api/v1/reports/export?report_type=audit&format=json",
        headers={
            "X-NEXORA-Workspace": "Store Manager (Admin)",
            "X-NEXORA-Demo-User": "demo_store_manager",
            "X-Correlation-ID": "corr-exp-json",
        },
    )
    assert json_res.status_code == 200
    parsed = json.loads(json_res.text)
    test_row = [i for i in parsed["items"] if i["action"] == "TEST_EVENT"][0]
    assert test_row["after_values"]["api_key"] == "[REDACTED]"
    assert test_row["after_values"]["safe_field"] == "ok"

    # Tier 1 REPORT_EXPORTED audit records exist
    with sys04_session_factory() as db:
        logs = db.execute(
            select(AuditLog).where(AuditLog.action == "REPORT_EXPORTED").order_by(AuditLog.id)
        ).scalars().all()
        assert len(logs) == 2
        assert logs[0].correlation_id == "corr-exp-csv"
        assert logs[0].after_values["format"] == "csv"
        assert logs[1].correlation_id == "corr-exp-json"
        assert logs[1].after_values["format"] == "json"
