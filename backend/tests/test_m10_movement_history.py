"""M10 Stage 1 focused tests: read-only stock movement history API."""

from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m09_inventory_mutations import m09_mut_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


def _seed_movements(db):
    p1 = Product(stock_code="MOV-100", description="Movement Item 1", base_uom="unit", is_active=True)
    p2 = Product(stock_code="MOV-200", description="Movement Item 2", base_uom="unit", is_active=True)
    db.add_all([p1, p2])
    db.flush()

    db.add_all(
        [
            Inventory(product_id=p1.id, current_quantity=Decimal("25.0000")),
            Inventory(product_id=p2.id, current_quantity=Decimal("10.0000")),
        ]
    )

    m1 = InventoryMovement(
        product_id=p1.id,
        movement_type="purchase_receipt",
        quantity_delta=Decimal("30.0000"),
        previous_quantity=Decimal("0.0000"),
        resulting_quantity=Decimal("30.0000"),
        reference_type="purchase_order",
        reference_id=101,
        reason="PO receipt",
        selected_workspace="purchase_manager",
        action_source="UI",
        operator_ref="pm-1",
        created_at=datetime(2026, 12, 1, 10, 0, 0),
    )
    m2 = InventoryMovement(
        product_id=p1.id,
        movement_type="damaged",
        quantity_delta=Decimal("-5.0000"),
        previous_quantity=Decimal("30.0000"),
        resulting_quantity=Decimal("25.0000"),
        reference_type="manual",
        reference_id=None,
        reason="Damaged box",
        selected_workspace="inventory_staff",
        action_source="UI",
        operator_ref="inv-1",
        created_at=datetime(2026, 12, 2, 10, 0, 0),
    )
    m3 = InventoryMovement(
        product_id=p2.id,
        movement_type="adjustment",
        quantity_delta=Decimal("10.0000"),
        previous_quantity=Decimal("0.0000"),
        resulting_quantity=Decimal("10.0000"),
        reference_type="manual",
        reference_id=None,
        reason="Opening count",
        selected_workspace="store_manager",
        action_source="API",
        operator_ref="mgr-1",
        created_at=datetime(2026, 12, 2, 10, 0, 0),
    )
    db.add_all([m1, m2, m3])
    db.flush()
    return {"p1": p1.id, "p2": p2.id, "m1": m1.id, "m2": m2.id, "m3": m3.id}


def test_global_and_product_movement_history_with_filters_pagination_and_precision(
    m09_mut_session_factory,
):
    with m09_mut_session_factory() as db:
        with db.begin():
            ids = _seed_movements(db)

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Global default sort (created_at desc, id desc tie-breaker)
            r_all = client.get("/api/v1/inventory/movements")
            assert r_all.status_code == 200
            body = r_all.json()
            assert body["total"] == 3
            assert [i["id"] for i in body["items"]] == [ids["m3"], ids["m2"], ids["m1"]]
            assert Decimal(body["items"][1]["previous_quantity"]) == Decimal("30.0000")
            assert Decimal(body["items"][1]["quantity_delta"]) == Decimal("-5.0000")
            assert Decimal(body["items"][1]["resulting_quantity"]) == Decimal("25.0000")

            # Product-specific history
            r_p1 = client.get(f"/api/v1/inventory/{ids['p1']}/movements")
            assert r_p1.status_code == 200
            assert r_p1.json()["total"] == 2
            assert [i["id"] for i in r_p1.json()["items"]] == [ids["m2"], ids["m1"]]

            # Filters: movement_type, reference_type, reference_id, selected_workspace, UTC date range
            assert client.get("/api/v1/inventory/movements?movement_type=damaged").json()["total"] == 1
            assert client.get("/api/v1/inventory/movements?reference_type=purchase_order&reference_id=101").json()["total"] == 1
            assert client.get("/api/v1/inventory/movements?selected_workspace=inventory_staff").json()["total"] == 1
            assert (
                client.get(
                    "/api/v1/inventory/movements?date_from=2026-12-02T00:00:00Z&date_to=2026-12-02T23:59:59Z"
                ).json()["total"]
                == 2
            )

            # Pagination + ascending sort
            r_page = client.get("/api/v1/inventory/movements?sort_by=created_at&sort_dir=asc&page=2&page_size=2")
            assert r_page.status_code == 200
            pbody = r_page.json()
            assert pbody["total"] == 3
            assert pbody["total_pages"] == 2
            assert [i["id"] for i in pbody["items"]] == [ids["m3"]]

            # Read-only guarantee: no audit logs created and ledger/inventory count unchanged
            assert db.execute(select(func.count(InventoryMovement.id))).scalar_one() == 3
            assert db.execute(select(func.count(AuditLog.id))).scalar_one() == 0
            assert client.post("/api/v1/inventory/movements", json={}).status_code == 405
            assert client.put("/api/v1/inventory/movements", json={}).status_code == 405
            assert client.delete("/api/v1/inventory/movements").status_code == 405
        finally:
            app.dependency_overrides.clear()


def test_movement_history_empty_missing_and_validation(m09_mut_session_factory):
    with m09_mut_session_factory() as db:
        with db.begin():
            p = Product(stock_code="EMPTY-1", description="No Moves", base_uom="unit", is_active=True)
            db.add(p)
            db.flush()

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Empty global & product history
            r_empty = client.get("/api/v1/inventory/movements")
            assert r_empty.status_code == 200
            assert r_empty.json() == {
                "items": [],
                "total": 0,
                "page": 1,
                "page_size": 25,
                "total_pages": 0,
            }
            r_p_empty = client.get(f"/api/v1/inventory/{p.id}/movements")
            assert r_p_empty.status_code == 200
            assert r_p_empty.json()["items"] == []

            # Missing product -> 404
            assert client.get("/api/v1/inventory/999999/movements").status_code == 404

            # Invalid filters & pagination -> 422
            assert client.get("/api/v1/inventory/movements?movement_type=bad").status_code == 422
            assert client.get("/api/v1/inventory/movements?reference_type=bad").status_code == 422
            assert client.get("/api/v1/inventory/movements?selected_workspace=bad").status_code == 422
            assert client.get("/api/v1/inventory/movements?sort_by=bad").status_code == 422
            assert client.get("/api/v1/inventory/movements?sort_dir=sideways").status_code == 422
            assert client.get("/api/v1/inventory/movements?page=0").status_code == 422
            assert client.get("/api/v1/inventory/movements?page_size=101").status_code == 422
            assert (
                client.get(
                    "/api/v1/inventory/movements?date_from=2026-12-05T00:00:00Z&date_to=2026-12-01T00:00:00Z"
                ).status_code
                == 422
            )
        finally:
            app.dependency_overrides.clear()
