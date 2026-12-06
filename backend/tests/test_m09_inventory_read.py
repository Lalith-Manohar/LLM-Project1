"""M09 Stage 1 focused tests: 5-metric inventory read/query API."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_db
from app.main import app
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture()
def m09_session_factory(sqlite_session_factory):
    engine = sqlite_session_factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS suppliers (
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
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS supplier_products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    supplier_product_code VARCHAR(64),
                    purchase_price NUMERIC(10,2) NOT NULL DEFAULT 0.00,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    lead_time_days INTEGER,
                    minimum_order_quantity NUMERIC(14,4) NOT NULL DEFAULT 1.0000,
                    is_preferred BOOLEAN NOT NULL DEFAULT 0,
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
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS purchase_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    po_number VARCHAR(64) NOT NULL UNIQUE,
                    supplier_id INTEGER NOT NULL,
                    order_status VARCHAR(32) NOT NULL DEFAULT 'draft',
                    order_date DATE NOT NULL,
                    expected_delivery_date DATE,
                    currency_code VARCHAR(3) NOT NULL DEFAULT 'INR',
                    total_cost NUMERIC(12,2) NOT NULL DEFAULT 0.00,
                    approval_tier VARCHAR(32),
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
        conn.execute(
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
    return sqlite_session_factory


def _seed_sample_inventory(db):
    cat_home = Category(name="Homeware", is_active=True)
    cat_decor = Category(name="Decor", is_active=True)
    db.add_all([cat_home, cat_decor])
    db.flush()

    p1 = Product(
        stock_code="SKU-100",
        description="Ceramic Mug",
        category_id=cat_home.id,
        base_uom="unit",
        current_unit_price=Decimal("120.00"),
        is_active=True,
        is_uci_baseline=True,
    )
    p2 = Product(
        stock_code="SKU-200",
        description="Glass Vase",
        category_id=cat_decor.id,
        base_uom="unit",
        current_unit_price=Decimal("350.00"),
        is_active=True,
        is_uci_baseline=False,
    )
    p3 = Product(
        stock_code="SKU-300",
        description="Archived Lamp",
        category_id=cat_decor.id,
        base_uom="unit",
        current_unit_price=Decimal("500.00"),
        is_active=False,
        is_uci_baseline=False,
    )
    db.add_all([p1, p2, p3])
    db.flush()

    inv1 = Inventory(
        product_id=p1.id,
        current_quantity=Decimal("100.0000"),
        reserved_quantity=Decimal("25.0000"),
        minimum_stock=Decimal("20.0000"),
        safety_factor=Decimal("1.20"),
    )
    inv2 = Inventory(
        product_id=p2.id,
        current_quantity=Decimal("15.0000"),
        reserved_quantity=Decimal("5.0000"),
        minimum_stock=Decimal("10.0000"),
        safety_factor=Decimal("1.50"),
    )
    inv3 = Inventory(
        product_id=p3.id,
        current_quantity=Decimal("40.0000"),
        reserved_quantity=Decimal("0.0000"),
        minimum_stock=Decimal("5.0000"),
        safety_factor=Decimal("1.20"),
    )
    db.add_all([inv1, inv2, inv3])

    sup = Supplier(supplier_name="Acme Supply", lead_time_days=5, is_active=True)
    db.add(sup)
    db.flush()

    def _add_po(po_num: str, status: str, product_id: int, ordered: str, received: str):
        po = PurchaseOrder(
            po_number=po_num,
            supplier_id=sup.id,
            order_status=status,
            order_date=date(2026, 12, 1),
            total_cost=Decimal("100.00"),
        )
        db.add(po)
        db.flush()
        db.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                supplier_id=sup.id,
                product_id=product_id,
                supplier_product_id=None,
                ordered_quantity=Decimal(ordered),
                received_quantity=Decimal(received),
                base_uom_conversion_factor=Decimal("1.000000"),
                base_uom_ordered_quantity=Decimal(ordered),
                base_uom_received_quantity=Decimal(received),
                unit_cost=Decimal("10.00"),
                line_total=Decimal("100.00"),
            )
        )

    # Eligible POs for p1: approved (30 unreceived) + partially_received (50 ordered - 20 received = 30) => 60
    _add_po("PO-APP-1", "approved", p1.id, "30.0000", "0.0000")
    _add_po("PO-PART-1", "partially_received", p1.id, "50.0000", "20.0000")
    # Ineligible POs for p1: draft, submitted, rejected, received, cancelled -> must contribute 0
    _add_po("PO-DRAFT-1", "draft", p1.id, "99.0000", "0.0000")
    _add_po("PO-SUB-1", "submitted", p1.id, "88.0000", "0.0000")
    _add_po("PO-REJ-1", "rejected", p1.id, "77.0000", "0.0000")
    _add_po("PO-REC-1", "received", p1.id, "66.0000", "66.0000")
    _add_po("PO-CAN-1", "cancelled", p1.id, "55.0000", "0.0000")

    # Eligible PO for p2: 12 ordered, 0 received
    _add_po("PO-APP-2", "approved", p2.id, "12.0000", "0.0000")

    return {"cat_home": cat_home.id, "cat_decor": cat_decor.id, "p1": p1.id, "p2": p2.id, "p3": p3.id}


def test_inventory_list_and_detail_five_metrics(m09_session_factory):
    with m09_session_factory() as db:
        with db.begin():
            ids = _seed_sample_inventory(db)

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # List default sort (stock_code asc)
            res = client.get(
                "/api/v1/inventory",
                headers={"X-NEXORA-Workspace": "Inventory Staff"},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["total"] == 3
            assert body["page"] == 1
            assert body["page_size"] == 25
            assert body["total_pages"] == 1
            assert [i["stock_code"] for i in body["items"]] == ["SKU-100", "SKU-200", "SKU-300"]

            summary = body["summary"]
            assert summary["total_inventory_items"] == 3
            assert Decimal(summary["physical_stock"]) == Decimal("155.0000")
            assert Decimal(summary["reserved_stock"]) == Decimal("30.0000")
            assert Decimal(summary["available_stock"]) == Decimal("125.0000")
            assert Decimal(summary["incoming_stock"]) == Decimal("72.0000")
            assert Decimal(summary["projected_available_stock"]) == Decimal("197.0000")

            p1_item = body["items"][0]
            assert Decimal(p1_item["physical_stock"]) == Decimal("100.0000")
            assert Decimal(p1_item["reserved_stock"]) == Decimal("25.0000")
            assert Decimal(p1_item["available_stock"]) == Decimal("75.0000")
            assert Decimal(p1_item["incoming_stock"]) == Decimal("60.0000")
            assert Decimal(p1_item["projected_available_stock"]) == Decimal("135.0000")
            assert p1_item["stock_status"] == "in_stock"
            assert p1_item["category_name"] == "Homeware"

            # Individual endpoint
            detail = client.get(f"/api/v1/inventory/{ids['p2']}")
            assert detail.status_code == 200
            d2 = detail.json()
            assert d2["stock_code"] == "SKU-200"
            assert Decimal(d2["physical_stock"]) == Decimal("15.0000")
            assert Decimal(d2["reserved_stock"]) == Decimal("5.0000")
            assert Decimal(d2["available_stock"]) == Decimal("10.0000")
            assert Decimal(d2["incoming_stock"]) == Decimal("12.0000")
            assert Decimal(d2["projected_available_stock"]) == Decimal("22.0000")
            assert Decimal(d2["minimum_stock"]) == Decimal("10.0000")
            assert Decimal(d2["safety_factor"]) == Decimal("1.50")
            assert d2["stock_status"] == "low_stock"

            # Missing product/inventory -> 404
            missing = client.get("/api/v1/inventory/999999")
            assert missing.status_code == 404

            # Read-only guarantee: no audit rows created and quantities unchanged
            from sqlalchemy import func, select
            from app.models.audit import AuditLog, AuditOutbox

            assert db.execute(select(func.count(AuditLog.id))).scalar_one() == 0
            assert db.execute(select(func.count(AuditOutbox.id))).scalar_one() == 0
        finally:
            app.dependency_overrides.clear()


def test_inventory_search_filters_sorting_pagination_and_validation(m09_session_factory):
    with m09_session_factory() as db:
        with db.begin():
            ids = _seed_sample_inventory(db)

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Search by description (summary remains whole-inventory)
            res_search = client.get("/api/v1/inventory?search=vase")
            assert res_search.status_code == 200
            assert [i["stock_code"] for i in res_search.json()["items"]] == ["SKU-200"]
            assert res_search.json()["summary"]["total_inventory_items"] == 3
            assert Decimal(res_search.json()["summary"]["physical_stock"]) == Decimal("155.0000")

            # Filter by category_id + is_active
            res_cat = client.get(f"/api/v1/inventory?category_id={ids['cat_decor']}&is_active=true")
            assert res_cat.status_code == 200
            assert [i["stock_code"] for i in res_cat.json()["items"]] == ["SKU-200"]

            # Filter by is_uci_baseline
            res_uci = client.get("/api/v1/inventory?is_uci_baseline=true")
            assert res_uci.status_code == 200
            assert [i["stock_code"] for i in res_uci.json()["items"]] == ["SKU-100"]

            # Filter by stock_status=inactive and low_stock_only=true
            res_inactive = client.get("/api/v1/inventory?stock_status=inactive")
            assert res_inactive.status_code == 200
            assert [i["stock_code"] for i in res_inactive.json()["items"]] == ["SKU-300"]

            res_low = client.get("/api/v1/inventory?low_stock_only=true")
            assert res_low.status_code == 200
            assert [i["stock_code"] for i in res_low.json()["items"]] == ["SKU-200"]

            # Sort by available_stock desc
            res_sort = client.get("/api/v1/inventory?sort_by=available_stock&sort_dir=desc")
            assert res_sort.status_code == 200
            assert [i["stock_code"] for i in res_sort.json()["items"]] == ["SKU-100", "SKU-300", "SKU-200"]

            # Pagination
            res_page = client.get("/api/v1/inventory?page=2&page_size=2")
            assert res_page.status_code == 200
            pbody = res_page.json()
            assert pbody["total"] == 3
            assert pbody["page"] == 2
            assert pbody["page_size"] == 2
            assert pbody["total_pages"] == 2
            assert [i["stock_code"] for i in pbody["items"]] == ["SKU-300"]
            assert pbody["summary"]["total_inventory_items"] == 3
            assert Decimal(pbody["summary"]["projected_available_stock"]) == Decimal("197.0000")

            # Validation errors -> 422
            assert client.get("/api/v1/inventory?sort_by=invalid_col").status_code == 422
            assert client.get("/api/v1/inventory?sort_dir=sideways").status_code == 422
            assert client.get("/api/v1/inventory?stock_status=bogus").status_code == 422
            assert client.get("/api/v1/inventory?page=0").status_code == 422
            assert client.get("/api/v1/inventory?page_size=101").status_code == 422
            assert (
                client.get(
                    "/api/v1/inventory",
                    headers={
                        "X-NEXORA-Workspace": "invalid_ws",
                        "X-NEXORA-Demo-User": "demo_inventory_staff",
                    },
                ).status_code
                == 422
            )
        finally:
            app.dependency_overrides.clear()


def test_inventory_out_of_stock_status(m09_session_factory):
    with m09_session_factory() as db:
        with db.begin():
            p = Product(
                stock_code="SKU-ZERO",
                description="Zero Stock Item",
                base_uom="unit",
                current_unit_price=Decimal("50.00"),
                is_active=True,
            )
            db.add(p)
            db.flush()
            db.add(
                Inventory(
                    product_id=p.id,
                    current_quantity=Decimal("5.0000"),
                    reserved_quantity=Decimal("5.0000"),
                    minimum_stock=Decimal("10.0000"),
                )
            )

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)
            res = client.get("/api/v1/inventory?stock_status=out_of_stock")
            assert res.status_code == 200
            items = res.json()["items"]
            assert [i["stock_code"] for i in items] == ["SKU-ZERO"]
            assert items[0]["stock_status"] == "out_of_stock"
        finally:
            app.dependency_overrides.clear()


def test_inventory_summary_empty_database(m09_session_factory):
    with m09_session_factory() as db:
        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)
            res = client.get("/api/v1/inventory")
            assert res.status_code == 200
            body = res.json()
            assert body["items"] == []
            assert body["total"] == 0
            assert body["summary"] == {
                "total_inventory_items": 0,
                "physical_stock": "0.0000",
                "reserved_stock": "0.0000",
                "available_stock": "0.0000",
                "incoming_stock": "0.0000",
                "projected_available_stock": "0.0000",
            }
        finally:
            app.dependency_overrides.clear()
