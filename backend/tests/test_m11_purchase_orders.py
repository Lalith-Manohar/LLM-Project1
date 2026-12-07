"""Tests for NEXORA M11 Stage B: Purchase Order Lifecycle & DDR-09 Governance."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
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
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderReceipt
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_m11_simulator import m11_sim_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m11_po_session_factory(
    m11_sim_session_factory: sessionmaker,  # noqa: F811
) -> sessionmaker:
    """Extend m11_sim_session_factory with Stage B tables in SQLite."""
    with m11_sim_session_factory() as db:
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
                CREATE TABLE IF NOT EXISTS purchase_order_approvals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_id INTEGER NOT NULL,
                    idempotency_key VARCHAR(128),
                    decision_event VARCHAR(32) NOT NULL,
                    approval_tier VARCHAR(32),
                    po_total_cost NUMERIC(12,2) NOT NULL,
                    tier1_limit_snapshot NUMERIC(12,2),
                    escalation_reason VARCHAR(255),
                    split_review_flagged BOOLEAN NOT NULL DEFAULT 0,
                    review_notes TEXT,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    event_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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
                CREATE TABLE IF NOT EXISTS purchase_order_receipts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_order_id INTEGER NOT NULL,
                    receipt_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                    notes VARCHAR(255),
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        db.commit()
    return m11_sim_session_factory


@pytest.fixture
def m11_po_client(m11_po_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the M11 Stage B SQLite session."""

    def override_get_db() -> Generator[Session, None, None]:
        with m11_po_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with LegacyAuthorizedTestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _seed_catalog_supplier_and_uom(db: Session) -> dict[str, int]:
    """Seed product, inventory, supplier, supplier_product, and box UoM."""
    p = Product(
        stock_code="SKU-PO-101",
        description="Ceramic Mug",
        base_uom="unit",
        current_unit_price=Decimal("150.00"),
        is_active=True,
    )
    db.add(p)
    db.flush()

    db.add(
        Inventory(
            product_id=p.id,
            current_quantity=Decimal("20.0000"),
            reserved_quantity=Decimal("5.0000"),
            minimum_stock=Decimal("15.0000"),
            safety_factor=Decimal("1.20"),
        )
    )

    sup = Supplier(supplier_name="Apex Ceramics", lead_time_days=7, is_active=True)
    db.add(sup)
    db.flush()

    sp = SupplierProduct(
        supplier_id=sup.id,
        product_id=p.id,
        supplier_product_code="APX-MUG-101",
        purchase_price=Decimal("100.00"),
        lead_time_days=5,
        minimum_order_quantity=Decimal("1.0000"),
        is_preferred=True,
        is_active=True,
    )
    db.add(sp)
    db.flush()

    db.execute(
        text(
            "INSERT INTO uom_conversions "
            "(product_id, uom_code, conversion_to_base, is_active, active_product_id, active_uom_code) "
            "VALUES (:pid, 'box', 12.000000, 1, :pid, 'box')"
        ),
        {"pid": p.id},
    )
    db.commit()
    return {"product_id": p.id, "supplier_id": sup.id, "supplier_product_id": sp.id}


def test_create_draft_list_detail_edit_and_uom_conversion(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    create_resp = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager", "X-Correlation-ID": "corr-po-create-1"},
        json={
            "supplier_id": ids["supplier_id"],
            "expected_delivery_date": (date.today() + timedelta(days=5)).isoformat(),
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "box",
                    "ordered_quantity": "2.0000",
                    "unit_cost": "1200.00",
                }
            ],
            "operator_ref": "pm-01",
        },
    )
    assert create_resp.status_code == 201
    po = create_resp.json()
    assert po["order_status"] == "draft"
    assert po["currency_code"] == "INR"
    assert Decimal(po["total_cost"]) == Decimal("2400.00")
    assert po["created_workspace"] == "purchase_manager"
    assert po["created_operator_ref"] == "pm-01"
    assert len(po["items"]) == 1
    item = po["items"][0]
    assert item["supplier_product_id"] == ids["supplier_product_id"]
    assert item["supplier_product_code_snapshot"] == "APX-MUG-101"
    assert item["lead_time_days_snapshot"] == 5
    assert Decimal(item["base_uom_conversion_factor"]) == Decimal("12.000000")
    assert Decimal(item["base_uom_ordered_quantity"]) == Decimal("24.0000")
    assert Decimal(item["line_total"]) == Decimal("2400.00")

    po_id = po["id"]

    # Draft PO contributes 0 to M09 incoming_stock
    inv_resp = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}")
    assert inv_resp.status_code == 200
    assert Decimal(inv_resp.json()["incoming_stock"]) == Decimal("0.0000")

    # List & Filter
    list_resp = m11_po_client.get(
        f"/api/v1/purchase-orders?supplier_id={ids['supplier_id']}&order_status=draft"
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["id"] == po_id

    # Detail
    detail_resp = m11_po_client.get(f"/api/v1/purchase-orders/{po_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["po_number"] == po["po_number"]

    # Edit draft
    edit_resp = m11_po_client.put(
        f"/api/v1/purchase-orders/{po_id}",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                }
            ]
        },
    )
    assert edit_resp.status_code == 200
    edited = edit_resp.json()
    assert edited["order_status"] == "draft"
    assert Decimal(edited["total_cost"]) == Decimal("1000.00")
    assert Decimal(edited["items"][0]["base_uom_ordered_quantity"]) == Decimal("10.0000")


def test_tier1_approval_and_post_approval_edit_invalidation(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    # Create PO total = 5000.00 (<= default 50000.00 Tier 1 limit)
    create_resp = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "50.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    )
    po_id = create_resp.json()["id"]

    # Submit
    sub_resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"review_notes": "Routine restock"},
    )
    assert sub_resp.status_code == 200
    sub = sub_resp.json()
    assert sub["order_status"] == "submitted"
    assert sub["escalation_required"] is False
    assert sub["split_review_flagged"] is False

    # Approve as Purchase Manager (Tier 1 routine)
    app_resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"review_notes": "Approved within Tier 1 limit", "operator_ref": "pm-approver"},
    )
    assert app_resp.status_code == 200
    approved = app_resp.json()
    assert approved["order_status"] == "approved"
    assert approved["approval_tier"] == "tier1_routine"
    assert approved["reviewed_workspace"] == "purchase_manager"
    assert [a["decision_event"] for a in approved["approvals"]] == ["submitted", "approved"]
    assert approved["approvals"][1]["approval_tier"] == "tier1_routine"

    # Duplicate approval must fail 409
    dup_resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    assert dup_resp.status_code == 409

    # M09 incoming_stock must now reflect 50.0000
    inv_resp = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}")
    assert inv_resp.status_code == 200
    assert Decimal(inv_resp.json()["incoming_stock"]) == Decimal("50.0000")

    # Post-approval edit of ordered_quantity invalidates approval -> resets to submitted
    inv_edit_resp = m11_po_client.put(
        f"/api/v1/purchase-orders/{po_id}",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "60.0000",
                    "unit_cost": "100.00",
                }
            ]
        },
    )
    assert inv_edit_resp.status_code == 200
    invalidated = inv_edit_resp.json()
    assert invalidated["order_status"] == "submitted"
    assert Decimal(invalidated["total_cost"]) == Decimal("6000.00")
    assert invalidated["approval_tier"] is None
    assert [a["decision_event"] for a in invalidated["approvals"]] == [
        "submitted",
        "approved",
        "invalidated",
    ]

    # M09 incoming_stock drops back to 0.0000 until re-approved
    inv_after = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}")
    assert Decimal(inv_after.json()["incoming_stock"]) == Decimal("0.0000")


def test_over_limit_and_split_po_escalation_governance(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    # Lower Tier 1 limit to 1000.00 as Store Manager; Purchase Manager forbidden
    pm_set_resp = m11_po_client.put(
        "/api/v1/settings/procurement",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"po_tier1_approval_limit": "1000.00"},
    )
    assert pm_set_resp.status_code == 403

    sm_set_resp = m11_po_client.put(
        "/api/v1/settings/procurement",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={"po_tier1_approval_limit": "1000.00", "po_split_count_threshold": 2},
    )
    assert sm_set_resp.status_code == 200
    assert Decimal(sm_set_resp.json()["po_tier1_approval_limit"]) == Decimal("1000.00")
    assert sm_set_resp.json()["po_split_count_threshold"] == 2

    # PO #1: 1500.00 (> 1000.00 limit -> over-limit escalation)
    po1_id = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "15.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()["id"]

    sub1 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    ).json()
    assert sub1["escalation_required"] is True
    assert "exceeds Tier 1 limit" in (sub1["escalation_reason"] or "")

    # Purchase Manager cannot approve escalated PO
    pm_app = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    assert pm_app.status_code == 403

    # Store Manager can approve escalated PO (tier2_store_manager)
    sm_app = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/approve",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={"review_notes": "Approved by Store Manager"},
    )
    assert sm_app.status_code == 200
    assert sm_app.json()["approval_tier"] == "tier2_store_manager"

    # PO #2: 500.00 (<= 1000.00 limit, but 2nd PO in split window -> split_review_flagged!)
    po2_id = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "5.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()["id"]

    sub2 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po2_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    ).json()
    assert sub2["split_review_flagged"] is True
    assert sub2["escalation_required"] is True

    # Purchase Manager blocked from approving split-flagged PO
    pm_app2 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po2_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    assert pm_app2.status_code == 403

    # Store Manager approves split-flagged PO
    sm_app2 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po2_id}/approve",
        headers={"X-NEXORA-Workspace": "store_manager"},
        json={"review_notes": "Split verified and approved"},
    )
    assert sm_app2.status_code == 200
    assert sm_app2.json()["approval_tier"] == "tier2_store_manager"


def test_reject_mandatory_notes_and_cancel_and_invalid_transitions(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    po_id = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()["id"]

    # Cannot approve draft directly
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/approve",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        ).status_code
        == 409
    )

    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )

    # Blank review_notes -> 422
    blank_reject = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/reject",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"review_notes": "   "},
    )
    assert blank_reject.status_code == 422

    # Valid reject
    rej = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/reject",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"review_notes": "Price too high"},
    )
    assert rej.status_code == 200
    assert rej.json()["order_status"] == "rejected"
    assert rej.json()["approvals"][-1]["decision_event"] == "rejected"

    # Cannot cancel rejected PO -> 409
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/cancel",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        ).status_code
        == 409
    )

    # Create another PO and cancel from draft
    po2_id = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "5.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()["id"]
    can_resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po2_id}/cancel",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={"review_notes": "No longer needed"},
    )
    assert can_resp.status_code == 200
    assert can_resp.json()["order_status"] == "cancelled"


def test_tier1_audit_write_and_fail_closed_rollback(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    class _FailingAuditService:
        def record_tier1_event(self, *args, **kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure")

        def record_tier2_event(self, *args, **kwargs):
            return None

    # Draft creation succeeds (Tier 2 outbox), then Tier 1 audit failure on submit rolls back state
    create_resp = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    po_id = create_resp.json()["id"]

    app.dependency_overrides[get_audit_service] = lambda: _FailingAuditService()
    try:
        sub_fail = m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/submit",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        )
        assert sub_fail.status_code == 500
    finally:
        app.dependency_overrides.pop(get_audit_service, None)

    with m11_po_session_factory() as db:
        po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id))
        assert po is not None
        assert po.order_status == "draft"

    # Successful submit records Tier 1 AuditLog
    ok_sub = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager", "X-Correlation-ID": "corr-audit-ok"},
        json={},
    )
    assert ok_sub.status_code == 200
    with m11_po_session_factory() as db:
        logs = db.scalars(
            select(AuditLog).where(AuditLog.entity_type == "purchase_order")
        ).all()
        assert len(logs) == 1
        assert logs[0].action == "PO_SUBMITTED"
        assert logs[0].correlation_id == "corr-audit-ok"


# ---------------------------------------------------------------------------
# Stage C: Atomic Purchase Order Receiving Tests
# ---------------------------------------------------------------------------


def test_receive_partial_multi_batch_uom_and_final_received_with_movements_and_audit(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    # Create & approve PO for 3 boxes (= 36 base units; unit_cost 1200.00 -> total 3600.00)
    create_resp = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "box",
                    "ordered_quantity": "3.0000",
                    "unit_cost": "1200.00",
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    po_id = create_resp.json()["id"]
    po_item_id = create_resp.json()["items"][0]["id"]

    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/submit",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        ).status_code
        == 200
    )
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/approve",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        ).status_code
        == 200
    )

    # Batch 1: Receive 1 box (= 12 base units) as inventory_staff
    recv1 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff", "X-Correlation-ID": "corr-recv-1"},
        json={
            "items": [{"purchase_order_item_id": po_item_id, "quantity_received": "1.0000"}],
            "notes": "First partial delivery",
            "operator_ref": "inv-01",
        },
    )
    assert recv1.status_code == 200
    r1 = recv1.json()
    assert r1["purchase_order"]["order_status"] == "partially_received"
    assert Decimal(r1["purchase_order"]["items"][0]["received_quantity"]) == Decimal("1.0000")
    assert Decimal(r1["purchase_order"]["items"][0]["base_uom_received_quantity"]) == Decimal("12.0000")
    assert len(r1["movement_ids"]) == 1
    assert Decimal(r1["receipt"]["items"][0]["base_uom_quantity_received"]) == Decimal("12.0000")

    # Physical stock: 20 + 12 = 32; reserved_stock stays 5; incoming_stock = 36 - 12 = 24
    inv_mid = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}").json()
    assert Decimal(inv_mid["physical_stock"]) == Decimal("32.0000")
    assert Decimal(inv_mid["reserved_stock"]) == Decimal("5.0000")
    assert Decimal(inv_mid["incoming_stock"]) == Decimal("24.0000")

    # Cancellation must be blocked after partial receipt
    can_after_partial = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/cancel",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    assert can_after_partial.status_code == 409

    # Batch 2: Receive remaining 2 boxes (= 24 base units) -> transitions to received
    recv2 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff", "X-Correlation-ID": "corr-recv-2"},
        json={
            "items": [{"purchase_order_item_id": po_item_id, "quantity_received": "2.0000"}],
            "notes": "Final delivery",
        },
    )
    assert recv2.status_code == 200
    r2 = recv2.json()
    assert r2["purchase_order"]["order_status"] == "received"
    assert Decimal(r2["purchase_order"]["items"][0]["received_quantity"]) == Decimal("3.0000")
    assert Decimal(r2["purchase_order"]["items"][0]["base_uom_received_quantity"]) == Decimal("36.0000")

    # Physical stock: 32 + 24 = 56; reserved_stock stays 5; incoming_stock = 0
    inv_final = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}").json()
    assert Decimal(inv_final["physical_stock"]) == Decimal("56.0000")
    assert Decimal(inv_final["reserved_stock"]) == Decimal("5.0000")
    assert Decimal(inv_final["incoming_stock"]) == Decimal("0.0000")

    # Further receiving on fully received PO must fail 409
    recv3 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "1.0000"}]},
    )
    assert recv3.status_code == 409

    # Verify M10 movements and SYS-02 Tier 1 audit logs
    with m11_po_session_factory() as db:
        mvs = db.scalars(
            select(InventoryMovement)
            .where(
                InventoryMovement.reference_type == "purchase_order",
                InventoryMovement.reference_id == po_id,
            )
            .order_by(InventoryMovement.id.asc())
        ).all()
        assert len(mvs) == 2
        assert all(m.movement_type == "purchase_receipt" for m in mvs)
        assert Decimal(mvs[0].quantity_delta) == Decimal("12.0000")
        assert Decimal(mvs[0].previous_quantity) == Decimal("20.0000")
        assert Decimal(mvs[0].resulting_quantity) == Decimal("32.0000")
        assert Decimal(mvs[1].quantity_delta) == Decimal("24.0000")
        assert Decimal(mvs[1].previous_quantity) == Decimal("32.0000")
        assert Decimal(mvs[1].resulting_quantity) == Decimal("56.0000")
        assert all(m.selected_workspace == "inventory_staff" for m in mvs)

        recv_logs = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "purchase_order",
                AuditLog.action == "PO_RECEIVED",
            )
        ).all()
        assert len(recv_logs) == 2


def test_receive_multiple_items_in_one_receipt(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)
        p2 = Product(
            stock_code="SKU-PO-102",
            description="Glass Tumbler",
            base_uom="unit",
            current_unit_price=Decimal("80.00"),
            is_active=True,
        )
        db.add(p2)
        db.flush()
        db.add(
            Inventory(
                product_id=p2.id,
                current_quantity=Decimal("10.0000"),
                reserved_quantity=Decimal("2.0000"),
                minimum_stock=Decimal("5.0000"),
                safety_factor=Decimal("1.20"),
            )
        )
        db.commit()
        p2_id = p2.id

    po = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                },
                {
                    "product_id": p2_id,
                    "uom_code": "unit",
                    "ordered_quantity": "8.0000",
                    "unit_cost": "50.00",
                },
            ],
        },
    ).json()
    po_id = po["id"]
    item1_id, item2_id = po["items"][0]["id"], po["items"][1]["id"]

    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )

    resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={
            "items": [
                {"purchase_order_item_id": item1_id, "quantity_received": "10.0000"},
                {"purchase_order_item_id": item2_id, "quantity_received": "5.0000"},
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["purchase_order"]["order_status"] == "partially_received"
    assert len(body["movement_ids"]) == 2
    assert len(body["receipt"]["items"]) == 2

    inv1 = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}").json()
    inv2 = m11_po_client.get(f"/api/v1/inventory/{p2_id}").json()
    assert Decimal(inv1["physical_stock"]) == Decimal("30.0000")
    assert Decimal(inv2["physical_stock"]) == Decimal("15.0000")
    assert Decimal(inv2["incoming_stock"]) == Decimal("3.0000")


def test_receive_validation_over_receipt_unsupported_status_and_workspace_isolation(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    po = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()
    po_id = po["id"]
    item_id = po["items"][0]["id"]

    # Draft cannot be received -> 409
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "1.0000"}]},
        ).status_code
        == 409
    )

    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    # Submitted cannot be received -> 409
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "1.0000"}]},
        ).status_code
        == 409
    )

    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )

    # Finance Staff forbidden -> 403
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "finance_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "1.0000"}]},
        ).status_code
        == 403
    )

    # Zero / negative quantity -> 422
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "0.0000"}]},
        ).status_code
        == 422
    )
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "-2.0000"}]},
        ).status_code
        == 422
    )

    # Duplicate item id -> 422
    assert (
        m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={
                "items": [
                    {"purchase_order_item_id": item_id, "quantity_received": "1.0000"},
                    {"purchase_order_item_id": item_id, "quantity_received": "2.0000"},
                ]
            },
        ).status_code
        == 422
    )

    # Over-receipt (> 10.0000) -> 409 and stock remains untouched
    over_resp = m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "11.0000"}]},
    )
    assert over_resp.status_code == 409
    inv = m11_po_client.get(f"/api/v1/inventory/{ids['product_id']}").json()
    assert Decimal(inv["physical_stock"]) == Decimal("20.0000")


def test_receive_atomic_rollback_on_audit_failure(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    po = m11_po_client.post(
        "/api/v1/purchase-orders",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={
            "supplier_id": ids["supplier_id"],
            "items": [
                {
                    "product_id": ids["product_id"],
                    "uom_code": "unit",
                    "ordered_quantity": "10.0000",
                    "unit_cost": "100.00",
                }
            ],
        },
    ).json()
    po_id = po["id"]
    item_id = po["items"][0]["id"]

    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/submit",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )
    m11_po_client.post(
        f"/api/v1/purchase-orders/{po_id}/approve",
        headers={"X-NEXORA-Workspace": "purchase_manager"},
        json={},
    )

    class _FailingAuditService:
        def record_tier1_event(self, *args, **kwargs):
            raise RuntimeError("Simulated Tier 1 audit failure during receive")

        def record_tier2_event(self, *args, **kwargs):
            return None

    app.dependency_overrides[get_audit_service] = lambda: _FailingAuditService()
    try:
        resp = m11_po_client.post(
            f"/api/v1/purchase-orders/{po_id}/receive",
            headers={"X-NEXORA-Workspace": "inventory_staff"},
            json={"items": [{"purchase_order_item_id": item_id, "quantity_received": "5.0000"}]},
        )
        assert resp.status_code == 500
    finally:
        app.dependency_overrides.pop(get_audit_service, None)

    # Full rollback verified across PO, receipt, inventory, and movement tables
    with m11_po_session_factory() as db:
        po_row = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id))
        assert po_row is not None
        assert po_row.order_status == "approved"
        assert len(db.scalars(select(PurchaseOrderReceipt)).all()) == 0
        assert len(db.scalars(select(InventoryMovement)).all()) == 0
        inv_row = db.scalar(select(Inventory).where(Inventory.product_id == ids["product_id"]))
        assert inv_row is not None
        assert Decimal(inv_row.current_quantity) == Decimal("20.0000")


def test_receive_idempotency_replay_and_conflict_handling(
    m11_po_client: TestClient,
    m11_po_session_factory: sessionmaker,
) -> None:
    with m11_po_session_factory() as db:
        ids = _seed_catalog_supplier_and_uom(db)

    def _create_approved_po() -> tuple[int, int]:
        po = m11_po_client.post(
            "/api/v1/purchase-orders",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={
                "supplier_id": ids["supplier_id"],
                "items": [
                    {
                        "product_id": ids["product_id"],
                        "uom_code": "unit",
                        "ordered_quantity": "10.0000",
                        "unit_cost": "100.00",
                    }
                ],
            },
        ).json()
        pid, iid = po["id"], po["items"][0]["id"]
        m11_po_client.post(
            f"/api/v1/purchase-orders/{pid}/submit",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        )
        m11_po_client.post(
            f"/api/v1/purchase-orders/{pid}/approve",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
            json={},
        )
        return pid, iid

    po1_id, item1_id = _create_approved_po()
    po2_id, item2_id = _create_approved_po()

    idem_key = "idem-recv-key-001"
    payload1 = {
        "items": [{"purchase_order_item_id": item1_id, "quantity_received": "4.0000"}],
        "notes": "Batch A",
        "idempotency_key": idem_key,
    }

    # First request
    r1 = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json=payload1,
    )
    assert r1.status_code == 200
    orig_receipt = r1.json()["receipt"]

    # Replay with same key + same PO + same payload -> returns original receipt, no duplicate mutations
    r_replay = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json=payload1,
    )
    assert r_replay.status_code == 200
    assert r_replay.json()["receipt"]["id"] == orig_receipt["id"]
    assert r_replay.json()["receipt"]["receipt_number"] == orig_receipt["receipt_number"]

    with m11_po_session_factory() as db:
        inv_row = db.scalar(select(Inventory).where(Inventory.product_id == ids["product_id"]))
        assert inv_row is not None
        assert Decimal(inv_row.current_quantity) == Decimal("24.0000")
        assert len(db.scalars(select(InventoryMovement)).all()) == 1
        assert len(db.scalars(select(PurchaseOrderReceipt)).all()) == 1
        recv_audits = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "purchase_order",
                AuditLog.action == "PO_RECEIVED",
            )
        ).all()
        assert len(recv_audits) == 1

    # Same key + different quantity -> 409 Conflict
    r_diff_qty = m11_po_client.post(
        f"/api/v1/purchase-orders/{po1_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={
            "items": [{"purchase_order_item_id": item1_id, "quantity_received": "5.0000"}],
            "notes": "Batch A",
            "idempotency_key": idem_key,
        },
    )
    assert r_diff_qty.status_code == 409

    # Same key + different PO -> 409 Conflict
    r_diff_po = m11_po_client.post(
        f"/api/v1/purchase-orders/{po2_id}/receive",
        headers={"X-NEXORA-Workspace": "inventory_staff"},
        json={
            "items": [{"purchase_order_item_id": item2_id, "quantity_received": "4.0000"}],
            "notes": "Batch A",
            "idempotency_key": idem_key,
        },
    )
    assert r_diff_po.status_code == 409
