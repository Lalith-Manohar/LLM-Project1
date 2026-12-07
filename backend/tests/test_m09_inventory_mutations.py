"""M09 Stage 2 focused tests: stock adjustments, settings, movements, and Tier 1 auditing."""

from decimal import Decimal

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, text

from app.api.routes.categories import get_audit_service
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.schemas.inventory import InventoryAdjustmentCreate, InventorySettingsUpdate
from app.services.audit_service import audit_service
from app.services.inventory_control_service import m09_inventory_control_service
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture()
def m09_mut_session_factory(m09_session_factory):
    engine = m09_session_factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(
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
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
    return m09_session_factory


def _seed_product_and_inventory(db, *, current="50.0000", reserved="10.0000", allow_fractional=False):
    p = Product(
        stock_code="ADJ-100",
        description="Adjustable Widget",
        base_uom="unit",
        allow_fractional_qty=allow_fractional,
        current_unit_price=Decimal("100.00"),
        is_active=True,
    )
    db.add(p)
    db.flush()
    inv = Inventory(
        product_id=p.id,
        current_quantity=Decimal(current),
        reserved_quantity=Decimal(reserved),
        minimum_stock=Decimal("10.0000"),
        safety_factor=Decimal("1.20"),
    )
    db.add(inv)
    db.flush()
    return p, inv


class _FailingAuditService:
    def record_tier1_event(self, session, event):
        raise RuntimeError("Simulated Tier 1 audit failure")

    def record_tier2_event(self, session, event):
        raise AssertionError("Tier 2 should not be called for M09 mutations")


def test_positive_and_negative_adjustments_create_movement_and_tier1_audit(m09_mut_session_factory):
    with m09_mut_session_factory() as db:
        with db.begin():
            p, inv = _seed_product_and_inventory(db)

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Positive adjustment
            r_pos = client.post(
                "/api/v1/inventory/adjustments",
                json={
                    "product_id": p.id,
                    "quantity_delta": "15",
                    "movement_type": "adjustment",
                    "reason": "Cycle count surplus",
                    "action_source": "API",
                    "operator_ref": "op-alice",
                },
                headers={
                    "X-NEXORA-Workspace": "Inventory Staff",
                    "X-Correlation-ID": "corr-adj-1",
                },
            )
            assert r_pos.status_code == 201
            b1 = r_pos.json()
            assert Decimal(b1["previous_quantity"]) == Decimal("50.0000")
            assert Decimal(b1["quantity_delta"]) == Decimal("15.0000")
            assert Decimal(b1["resulting_quantity"]) == Decimal("65.0000")
            assert Decimal(b1["inventory"]["available_stock"]) == Decimal("55.0000")

            # Negative damaged write-off
            r_neg = client.post(
                "/api/v1/inventory/adjustments",
                json={
                    "product_id": p.id,
                    "quantity_delta": "-5",
                    "movement_type": "damaged",
                    "reason": "Damaged in aisle",
                },
                headers={
                    "X-NEXORA-Workspace": "Store Manager (Admin)",
                    "X-Correlation-ID": "corr-adj-2",
                },
            )
            assert r_neg.status_code == 201
            b2 = r_neg.json()
            assert Decimal(b2["resulting_quantity"]) == Decimal("60.0000")

            movements = db.execute(select(InventoryMovement).order_by(InventoryMovement.id)).scalars().all()
            assert len(movements) == 2
            assert movements[0].selected_workspace == "inventory_staff"
            assert movements[0].action_source == "API"
            assert movements[0].operator_ref == "op-alice"
            assert movements[0].reference_type == "manual"
            assert movements[1].movement_type == "damaged"

            audits = db.execute(select(AuditLog).order_by(AuditLog.id)).scalars().all()
            assert len(audits) == 2
            assert all(a.audit_tier == "TIER_1_FAIL_CLOSED" for a in audits)
            assert audits[0].correlation_id == "corr-adj-1"
            assert audits[0].selected_workspace == "inventory_staff"
            assert audits[0].after_values["movement_id"] == movements[0].id
        finally:
            app.dependency_overrides.clear()


def test_adjustment_guards_negative_reserved_missing_and_validation(m09_mut_session_factory):
    with m09_mut_session_factory() as db:
        with db.begin():
            p, _ = _seed_product_and_inventory(db, current="20.0000", reserved="15.0000")

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Negative stock prevention -> 409
            r_neg = client.post(
                "/api/v1/inventory/adjustments",
                json={"product_id": p.id, "quantity_delta": "-25", "reason": "Too large"},
            )
            assert r_neg.status_code == 409

            # Reserved stock protection (20 - 6 = 14 < 15 reserved) -> 409
            r_res = client.post(
                "/api/v1/inventory/adjustments",
                json={"product_id": p.id, "quantity_delta": "-6", "reason": "Would breach reserved"},
            )
            assert r_res.status_code == 409

            # Missing inventory -> 404
            r_miss = client.post(
                "/api/v1/inventory/adjustments",
                json={"product_id": 999999, "quantity_delta": "1", "reason": "Missing"},
            )
            assert r_miss.status_code == 404

            # Validation errors -> 422
            assert (
                client.post(
                    "/api/v1/inventory/adjustments",
                    json={"product_id": p.id, "quantity_delta": "0", "reason": "Zero"},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/inventory/adjustments",
                    json={"product_id": p.id, "quantity_delta": "1", "reason": "   "},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/inventory/adjustments",
                    json={
                        "product_id": p.id,
                        "quantity_delta": "2",
                        "movement_type": "damaged",
                        "reason": "Positive damaged invalid",
                    },
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/inventory/adjustments",
                    json={"product_id": p.id, "quantity_delta": "1.5", "reason": "Fractional disallowed"},
                ).status_code
                == 422
            )
        finally:
            app.dependency_overrides.clear()


def test_adjustment_rolls_back_on_audit_or_movement_failure(m09_mut_session_factory, monkeypatch):
    with m09_mut_session_factory() as db:
        with db.begin():
            p, _ = _seed_product_and_inventory(db, current="50.0000", reserved="10.0000")

        # 1. Audit failure rolls back inventory & movement
        with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
            m09_inventory_control_service.adjust_stock(
                db,
                InventoryAdjustmentCreate(product_id=p.id, quantity_delta=Decimal("10"), reason="Audit fail"),
                audit_service=_FailingAuditService(),
            )
        inv = db.execute(select(Inventory).where(Inventory.product_id == p.id)).scalar_one()
        assert Decimal(str(inv.current_quantity)) == Decimal("50.0000")
        assert db.execute(select(func.count(InventoryMovement.id))).scalar_one() == 0
        assert db.execute(select(func.count(AuditLog.id))).scalar_one() == 0

        # 2. Movement failure rolls back inventory update
        from app.services import inventory_control_service

        def _bad_movement(*args, **kwargs):
            raise RuntimeError("Simulated movement insert failure")

        monkeypatch.setattr(inventory_control_service, "InventoryMovement", _bad_movement)
        with pytest.raises(RuntimeError, match="Simulated movement insert failure"):
            m09_inventory_control_service.adjust_stock(
                db,
                InventoryAdjustmentCreate(product_id=p.id, quantity_delta=Decimal("10"), reason="Move fail"),
                audit_service=audit_service,
            )
        inv_after = db.execute(select(Inventory).where(Inventory.product_id == p.id)).scalar_one()
        assert Decimal(str(inv_after.current_quantity)) == Decimal("50.0000")


def test_concurrent_adjustments_preserve_exact_balance(m09_mut_session_factory):
    with m09_mut_session_factory() as db_seed:
        with db_seed.begin():
            p, _ = _seed_product_and_inventory(db_seed, current="100.0000", reserved="0.0000")

    # Two independent sessions reading and applying sequential locked adjustments
    with m09_mut_session_factory() as db1, m09_mut_session_factory() as db2:
        m09_inventory_control_service.adjust_stock(
            db1,
            InventoryAdjustmentCreate(product_id=p.id, quantity_delta=Decimal("15"), reason="Worker 1"),
            audit_service=audit_service,
        )
        m09_inventory_control_service.adjust_stock(
            db2,
            InventoryAdjustmentCreate(product_id=p.id, quantity_delta=Decimal("-4"), reason="Worker 2"),
            audit_service=audit_service,
        )

    with m09_mut_session_factory() as db_check:
        inv = db_check.execute(select(Inventory).where(Inventory.product_id == p.id)).scalar_one()
        assert Decimal(str(inv.current_quantity)) == Decimal("111.0000")
        moves = db_check.execute(select(InventoryMovement).order_by(InventoryMovement.id)).scalars().all()
        assert len(moves) == 2
        assert Decimal(str(moves[0].resulting_quantity)) == Decimal("115.0000")
        assert Decimal(str(moves[1].previous_quantity)) == Decimal("115.0000")
        assert Decimal(str(moves[1].resulting_quantity)) == Decimal("111.0000")


def test_settings_update_validation_audit_and_rollback(m09_mut_session_factory):
    with m09_mut_session_factory() as db:
        with db.begin():
            p, _ = _seed_product_and_inventory(db, current="50.0000", reserved="10.0000")

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Partial update: only minimum_stock -> preserves safety_factor=1.20
            r1 = client.put(
                f"/api/v1/inventory/{p.id}/settings",
                json={"minimum_stock": "25.0000", "operator_ref": "mgr-1"},
                headers={"X-NEXORA-Workspace": "Store Manager (Admin)", "X-Correlation-ID": "corr-set-1"},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert Decimal(d1["minimum_stock"]) == Decimal("25.0000")
            assert Decimal(d1["safety_factor"]) == Decimal("1.20")

            # Update safety_factor -> preserves minimum_stock=25.0000
            r2 = client.put(
                f"/api/v1/inventory/{p.id}/settings",
                json={"safety_factor": "1.50"},
            )
            assert r2.status_code == 200
            assert Decimal(r2.json()["minimum_stock"]) == Decimal("25.0000")
            assert Decimal(r2.json()["safety_factor"]) == Decimal("1.50")

            # Validation errors -> 422
            assert client.put(f"/api/v1/inventory/{p.id}/settings", json={"safety_factor": "0.99"}).status_code == 422
            assert client.put(f"/api/v1/inventory/{p.id}/settings", json={"minimum_stock": "-1"}).status_code == 422
            assert client.put(f"/api/v1/inventory/{p.id}/settings", json={}).status_code == 422
            assert client.put("/api/v1/inventory/999999/settings", json={"minimum_stock": "5"}).status_code == 404

            audits = db.execute(select(AuditLog).order_by(AuditLog.id)).scalars().all()
            assert len(audits) == 2
            assert audits[0].action == "INVENTORY_SETTINGS_UPDATED"
            assert audits[0].correlation_id == "corr-set-1"
            assert audits[0].selected_workspace == "store_manager"
            assert audits[0].operator_ref == "mgr-1"

            # Audit failure rollback on settings update
            with pytest.raises(RuntimeError, match="Simulated Tier 1 audit failure"):
                m09_inventory_control_service.update_settings(
                    db,
                    p.id,
                    InventorySettingsUpdate(minimum_stock=Decimal("99.0000")),
                    audit_service=_FailingAuditService(),
                )
            inv = db.execute(select(Inventory).where(Inventory.product_id == p.id)).scalar_one()
            assert Decimal(str(inv.minimum_stock)) == Decimal("25.0000")
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.pop(get_audit_service, None)
