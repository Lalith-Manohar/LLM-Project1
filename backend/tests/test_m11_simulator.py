"""M11 Stage A focused tests: stateless procurement simulator."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, text

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog, AuditOutbox
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.services import simulator_service
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture()
def m11_sim_session_factory(m09_session_factory):
    engine = m09_session_factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS supplier_products"))
        conn.execute(
            text(
                """
                CREATE TABLE supplier_products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    supplier_product_code VARCHAR(64),
                    purchase_price NUMERIC(10, 2) NOT NULL,
                    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                    lead_time_days INTEGER,
                    minimum_order_quantity NUMERIC(14, 4) NOT NULL DEFAULT 1.0000,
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
    return m09_session_factory


def _seed_simulator_data(db):
    p = Product(
        stock_code="SIM-100",
        description="Simulator Widget",
        base_uom="unit",
        current_unit_price=Decimal("150.00"),
        is_active=True,
    )
    p_no_lt = Product(
        stock_code="SIM-NOLT",
        description="No Lead Time Widget",
        base_uom="unit",
        current_unit_price=Decimal("80.00"),
        is_active=True,
    )
    db.add_all([p, p_no_lt])
    db.flush()

    # p: Physical=50, Reserved=10 => Available=40; safety_factor=1.25
    db.add(
        Inventory(
            product_id=p.id,
            current_quantity=Decimal("50.0000"),
            reserved_quantity=Decimal("10.0000"),
            minimum_stock=Decimal("15.0000"),
            safety_factor=Decimal("1.25"),
        )
    )
    db.add(
        Inventory(
            product_id=p_no_lt.id,
            current_quantity=Decimal("20.0000"),
            reserved_quantity=Decimal("0.0000"),
            minimum_stock=Decimal("5.0000"),
            safety_factor=Decimal("1.20"),
        )
    )

    sup_pref = Supplier(supplier_name="Preferred Vendor", lead_time_days=10, is_active=True)
    sup_fallback = Supplier(supplier_name="Fallback Vendor", lead_time_days=12, is_active=True)
    sup_no_lt = Supplier(supplier_name="No LT Vendor", lead_time_days=None, is_active=True)
    db.add_all([sup_pref, sup_fallback, sup_no_lt])
    db.flush()

    # Supplier-product LT=6 overrides sup_pref.lead_time_days=10
    db.add(
        SupplierProduct(
            supplier_id=sup_pref.id,
            product_id=p.id,
            supplier_product_code="PV-100",
            purchase_price=Decimal("90.00"),
            lead_time_days=6,
            is_preferred=True,
            is_active=True,
        )
    )
    # Supplier-product with NULL lead_time_days falls back to sup_fallback.lead_time_days=12
    db.add(
        SupplierProduct(
            supplier_id=sup_fallback.id,
            product_id=p.id,
            supplier_product_code="FV-100",
            purchase_price=Decimal("95.00"),
            lead_time_days=None,
            is_preferred=False,
            is_active=True,
        )
    )

    # Approved PO adding 15 Incoming Stock for p -> Projected Available = 40 + 15 = 55
    po = PurchaseOrder(
        po_number="PO-SIM-1",
        supplier_id=sup_pref.id,
        order_status="approved",
        order_date=date(2026, 12, 1),
        total_cost=Decimal("1350.00"),
    )
    db.add(po)
    db.flush()
    db.add(
        PurchaseOrderItem(
            purchase_order_id=po.id,
            supplier_id=sup_pref.id,
            product_id=p.id,
            ordered_quantity=Decimal("15.0000"),
            received_quantity=Decimal("0.0000"),
            base_uom_conversion_factor=Decimal("1.000000"),
            base_uom_ordered_quantity=Decimal("15.0000"),
            base_uom_received_quantity=Decimal("0.0000"),
            unit_cost=Decimal("90.00"),
            line_total=Decimal("1350.00"),
        )
    )
    db.flush()
    return {
        "p": p.id,
        "p_no_lt": p_no_lt.id,
        "sup_pref": sup_pref.id,
        "sup_fallback": sup_fallback.id,
        "sup_no_lt": sup_no_lt.id,
    }


def test_simulator_formulas_ceiling_lead_time_hierarchy_and_statelessness(m11_sim_session_factory):
    with m11_sim_session_factory() as db:
        with db.begin():
            ids = _seed_simulator_data(db)

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # 1. Supplier-product LT=6, Forecast=300 over 30d => LTD=(300/30)*6 = 60.0000
            #    Threshold = 60 * 1.25 = 75.0000; Projected=55.0000 => Gap=20 => Suggested=20
            r1 = client.post(
                "/api/v1/simulator/calculate",
                json={
                    "product_id": ids["p"],
                    "forecast_horizon_days": 30,
                    "forecast_override": "300",
                    "simulated_po_quantity": "25",
                },
                headers={"X-NEXORA-Workspace": "Purchase Manager"},
            )
            assert r1.status_code == 200
            b1 = r1.json()
            assert b1["lead_time_days"] == 6
            assert b1["lead_time_source"] == "supplier_product"
            assert Decimal(b1["physical_stock"]) == Decimal("50.0000")
            assert Decimal(b1["reserved_stock"]) == Decimal("10.0000")
            assert Decimal(b1["available_stock"]) == Decimal("40.0000")
            assert Decimal(b1["incoming_stock"]) == Decimal("15.0000")
            assert Decimal(b1["projected_available_stock"]) == Decimal("55.0000")
            assert Decimal(b1["lead_time_demand"]) == Decimal("60.0000")
            assert Decimal(b1["replenishment_risk_threshold"]) == Decimal("75.0000")
            assert b1["suggested_po_quantity"] == 20
            assert Decimal(b1["simulated_ending_stock"]) == Decimal("20.0000")
            assert b1["lead_time_risk_status"] == "AT_RISK"

            # 2. Ceiling rounding check: Forecast=100 over 30d, LT=7, safety=1.20
            #    LTD = 23.3333, Threshold = 28.0000; or Forecast=101 over 30d, LT=6 -> 20.2 * 1.25 = 25.25
            r_ceil = client.post(
                "/api/v1/simulator/calculate",
                json={
                    "product_id": ids["p"],
                    "forecast_horizon_days": 30,
                    "forecast_override": "301",
                },
            )
            assert r_ceil.status_code == 200
            # (301/30)*6 = 60.2000; * 1.25 = 75.2500; 75.2500 - 55 = 20.25 -> ceil = 21
            assert r_ceil.json()["suggested_po_quantity"] == 21

            # 3. Sufficient stock => suggested_po_quantity = 0, risk = LOW
            r_low = client.post(
                "/api/v1/simulator/calculate",
                json={
                    "product_id": ids["p"],
                    "forecast_horizon_days": 90,
                    "forecast_override": "90",
                },
            )
            assert r_low.status_code == 200
            assert r_low.json()["suggested_po_quantity"] == 0
            assert r_low.json()["lead_time_risk_status"] == "LOW"

            # 4. Supplier-level fallback when supplier_products.lead_time_days is NULL
            r_fb = client.post(
                "/api/v1/simulator/calculate",
                json={
                    "product_id": ids["p"],
                    "supplier_id": ids["sup_fallback"],
                    "forecast_horizon_days": 15,
                    "forecast_override": "150",
                },
            )
            assert r_fb.status_code == 200
            assert r_fb.json()["lead_time_days"] == 12
            assert r_fb.json()["lead_time_source"] == "supplier_default"

            # 5. Missing lead time => UNAVAILABLE
            r_unavail = client.post(
                "/api/v1/simulator/calculate",
                json={
                    "product_id": ids["p_no_lt"],
                    "supplier_id": ids["sup_no_lt"],
                    "forecast_horizon_days": 7,
                    "forecast_override": "70",
                },
            )
            assert r_unavail.status_code == 200
            assert r_unavail.json()["lead_time_days"] is None
            assert r_unavail.json()["lead_time_source"] == "UNAVAILABLE"
            assert r_unavail.json()["lead_time_risk_status"] == "UNAVAILABLE"
            assert r_unavail.json()["suggested_po_quantity"] is None

            # Confirm zero DB writes across POs, audit logs, and outbox
            assert db.execute(select(func.count(PurchaseOrder.id))).scalar_one() == 1
            assert db.execute(select(func.count(AuditLog.id))).scalar_one() == 0
            assert db.execute(select(func.count(AuditOutbox.id))).scalar_one() == 0
        finally:
            app.dependency_overrides.clear()


def test_simulator_ml_forecast_integration_and_error_validation(m11_sim_session_factory, monkeypatch):
    with m11_sim_session_factory() as db:
        with db.begin():
            ids = _seed_simulator_data(db)

        monkeypatch.setattr(simulator_service.prediction_service, "ensure_loaded", lambda: None)
        monkeypatch.setattr(
            simulator_service.prediction_service,
            "get_forecast",
            lambda req: SimpleNamespace(
                predictions={7: 70.0},
                model_version="v1.0-test",
            ),
        )

        def _override_get_db():
            yield db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            client = LegacyAuthorizedTestClient(app)

            # Uses M12 prediction_service when forecast_override omitted
            r_ml = client.post(
                "/api/v1/simulator/calculate",
                json={"product_id": ids["p"], "forecast_horizon_days": 7},
            )
            assert r_ml.status_code == 200
            assert Decimal(r_ml.json()["forecast_demand"]) == Decimal("70.0000")
            assert "ml_baseline" in r_ml.json()["forecast_source"]

            # Missing product / supplier -> 404
            assert (
                client.post(
                    "/api/v1/simulator/calculate",
                    json={"product_id": 999999, "forecast_override": "10"},
                ).status_code
                == 404
            )
            assert (
                client.post(
                    "/api/v1/simulator/calculate",
                    json={"product_id": ids["p"], "supplier_id": 999999, "forecast_override": "10"},
                ).status_code
                == 404
            )

            # Invalid horizon, safety factor < 1.00, negative forecast -> 422
            assert (
                client.post(
                    "/api/v1/simulator/calculate",
                    json={"product_id": ids["p"], "forecast_horizon_days": 10, "forecast_override": "10"},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/simulator/calculate",
                    json={"product_id": ids["p"], "safety_factor_override": "0.95", "forecast_override": "10"},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/v1/simulator/calculate",
                    json={"product_id": ids["p"], "forecast_override": "-5"},
                ).status_code
                == 422
            )
        finally:
            app.dependency_overrides.clear()
