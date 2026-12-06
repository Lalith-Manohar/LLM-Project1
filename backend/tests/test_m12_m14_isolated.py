"""Unit and API tests for isolated M12 Demand Forecasting and M14 Predictive Planner."""

from datetime import date
from decimal import Decimal
import sys
from pathlib import Path
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.category import Category
from app.models.demand import DailyDemandObservation
from app.models.demo_user import DemoUser
from app.models.forecasting import Forecast, ModelRun
from app.models.inventory import Inventory
from app.models.monitoring import Alert, AnomalyEvent
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct

TEST_TABLES = [
    Category.__table__,
    Product.__table__,
    Inventory.__table__,
    Supplier.__table__,
    SupplierProduct.__table__,
    PurchaseOrder.__table__,
    PurchaseOrderItem.__table__,
    DailyDemandObservation.__table__,
    ModelRun.__table__,
    Forecast.__table__,
    AuditLog.__table__,
    AnomalyEvent.__table__,
    Alert.__table__,
    DemoUser.__table__,
]


class TestM12AndM14Isolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        event.listen(
            cls.engine,
            "connect",
            lambda dbapi_conn, _rec: dbapi_conn.create_function(
                "IF", 3, lambda cond, t_val, f_val: t_val if cond else f_val, deterministic=True
            ),
        )
        cls._saved_defaults = []
        cls._saved_pk_types = []
        from sqlalchemy import Integer, text as sa_text
        from sqlalchemy.schema import DefaultClause
        for tbl in TEST_TABLES:
            for col in tbl.columns:
                if col.primary_key and col.autoincrement:
                    cls._saved_pk_types.append((col, col.type))
                    col.type = Integer()
                if col.server_default is not None:
                    txt = str(getattr(col.server_default, "arg", ""))
                    if "CURRENT_TIMESTAMP" in txt or "ON UPDATE" in txt:
                        cls._saved_defaults.append((col, col.server_default))
                        col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
        Base.metadata.create_all(bind=cls.engine, tables=TEST_TABLES)
        cls.TestingSessionLocal = sessionmaker(
            bind=cls.engine, autoflush=False, autocommit=False, expire_on_commit=False
        )

        def override_get_db():
            db = cls.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

        # Seed M01 products, M09 inventory, M02 suppliers/mappings, and M11 POs
        with cls.TestingSessionLocal() as db:
            db.add_all([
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
            ])
            sup_fast = Supplier(id=1, supplier_name="FastVendor", lead_time_days=10, is_active=True)
            sup_no_lt = Supplier(id=2, supplier_name="NoLeadTimeVendor", lead_time_days=None, is_active=True)
            db.add_all([sup_fast, sup_no_lt])
            db.flush()

            p_crit = Product(id=1, stock_code="SKU-CRIT", description="Critical Item", is_active=True)
            p_unavail = Product(id=2, stock_code="SKU-UNAVAIL", description="No Lead Time Item", is_active=True)
            p_safe = Product(id=3, stock_code="SKU-SAFE", description="Safe Item", is_active=True)
            db.add_all([p_crit, p_unavail, p_safe])
            db.flush()

            db.add_all([
                Inventory(id=1, product_id=p_crit.id, current_quantity=Decimal("5.0000"), reserved_quantity=Decimal("2.0000")),
                Inventory(id=2, product_id=p_unavail.id, current_quantity=Decimal("20.0000"), reserved_quantity=Decimal("0.0000")),
                Inventory(id=3, product_id=p_safe.id, current_quantity=Decimal("500.0000"), reserved_quantity=Decimal("10.0000")),
            ])

            sp_crit = SupplierProduct(
                id=1,
                supplier_id=sup_fast.id,
                product_id=p_crit.id,
                purchase_price=Decimal("50.00"),
                lead_time_days=5,
                is_preferred=True,
                is_active=True,
            )
            sp_unavail = SupplierProduct(
                id=2,
                supplier_id=sup_no_lt.id,
                product_id=p_unavail.id,
                purchase_price=Decimal("40.00"),
                lead_time_days=None,
                is_preferred=True,
                is_active=True,
            )
            sp_safe = SupplierProduct(
                id=3,
                supplier_id=sup_fast.id,
                product_id=p_safe.id,
                purchase_price=Decimal("25.00"),
                lead_time_days=None,  # Falls back to sup_fast.lead_time_days = 10
                is_preferred=True,
                is_active=True,
            )
            db.add_all([sp_crit, sp_unavail, sp_safe])
            db.flush()

            # Approved PO should count toward incoming_stock; draft PO must NOT (DDR-02)
            po_approved = PurchaseOrder(
                id=1,
                po_number="PO-APP-001",
                supplier_id=sup_fast.id,
                order_status="approved",
                order_date=date.today(),
            )
            po_draft = PurchaseOrder(
                id=2,
                po_number="PO-DRF-001",
                supplier_id=sup_fast.id,
                order_status="draft",
                order_date=date.today(),
            )
            db.add_all([po_approved, po_draft])
            db.flush()

            db.add_all([
                PurchaseOrderItem(
                    id=1,
                    purchase_order_id=po_approved.id,
                    supplier_id=sup_fast.id,
                    product_id=p_crit.id,
                    supplier_product_id=sp_crit.id,
                    ordered_quantity=Decimal("10.0000"),
                    received_quantity=Decimal("3.0000"),
                    base_uom_ordered_quantity=Decimal("10.0000"),
                    base_uom_received_quantity=Decimal("3.0000"),
                    unit_cost=Decimal("50.00"),
                    line_total=Decimal("500.00"),
                ),
                PurchaseOrderItem(
                    id=2,
                    purchase_order_id=po_draft.id,
                    supplier_id=sup_fast.id,
                    product_id=p_crit.id,
                    supplier_product_id=sp_crit.id,
                    ordered_quantity=Decimal("99.0000"),
                    received_quantity=Decimal("0.0000"),
                    base_uom_ordered_quantity=Decimal("99.0000"),
                    base_uom_received_quantity=Decimal("0.0000"),
                    unit_cost=Decimal("50.00"),
                    line_total=Decimal("4950.00"),
                ),
            ])
            db.commit()

    @classmethod
    def tearDownClass(cls):
        for col, orig_type in cls._saved_pk_types:
            col.type = orig_type
        for col, orig in cls._saved_defaults:
            col.server_default = orig
        app.dependency_overrides.clear()

    def test_m12_sku_lookup_and_persistence(self):
        resp = self.client.get(
            "/api/v1/forecast/sku/SKU-CRIT?persist=true",
            headers={
                "X-NEXORA-Workspace": "finance_staff",
                "X-NEXORA-Demo-User": "demo_finance_staff",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["stock_code"], "SKU-CRIT")
        self.assertTrue(body["persisted_to_db"])
        self.assertEqual(len(body["persisted_runs"]), 4)
        for val in body["predictions"].values():
            self.assertGreaterEqual(val, 0.0)

    def test_m14_workspace_visibility_blocks_finance_staff(self):
        resp = self.client.get(
            "/api/v1/planner/recommendations",
            headers={
                "X-NEXORA-Workspace": "finance_staff",
                "X-NEXORA-Demo-User": "demo_finance_staff",
            },
        )
        self.assertEqual(resp.status_code, 403)

    def test_m14_recommendations_and_lead_time_integrity(self):
        resp = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30",
            headers={
                "X-NEXORA-Workspace": "purchase_manager",
                "X-NEXORA-Demo-User": "demo_purchase_manager",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        by_code = {item["stock_code"]: item for item in body["items"]}

        # DDR-01: SKU-UNAVAIL must remain UNAVAILABLE
        self.assertEqual(by_code["SKU-UNAVAIL"]["risk_status"], "UNAVAILABLE")
        self.assertIsNone(by_code["SKU-UNAVAIL"]["supplier_info"]["lead_time_days"])

        # DDR-07: SKU-SAFE falls back to supplier.lead_time_days = 10
        self.assertEqual(by_code["SKU-SAFE"]["supplier_info"]["lead_time_days"], 10)
        self.assertEqual(by_code["SKU-SAFE"]["supplier_info"]["lead_time_source"], "suppliers")

        # DDR-02 & DDR-03: SKU-CRIT incoming excludes draft PO (10 - 3 = 7)
        crit_stock = by_code["SKU-CRIT"]["stock_metrics"]
        self.assertEqual(crit_stock["physical_stock"], 5.0)
        self.assertEqual(crit_stock["reserved_stock"], 2.0)
        self.assertEqual(crit_stock["available_stock"], 3.0)
        self.assertEqual(crit_stock["incoming_stock"], 7.0)
        self.assertEqual(crit_stock["projected_available_stock"], 10.0)

    def test_m14_refresh_alerts_dedup_workspace_isolation_and_failure_safety(self):
        from unittest.mock import patch
        from sqlalchemy import select
        from app.services.planner_service import planner_service

        # Seed persisted forecasts for CRITICAL (SKU-CRIT) and an ELEVATED SKU (SKU-ELEV)
        with self.TestingSessionLocal() as db:
            run = db.execute(
                select(ModelRun).where(ModelRun.horizon_days == 30).limit(1)
            ).scalar_one_or_none()
            if run is None:
                run = ModelRun(
                    model_name="NEXORA_D_30",
                    model_version="m14_test_v1",
                    model_generation="production",
                    horizon_days=30,
                    training_start_date=date(2026, 1, 1),
                    training_end_date=date(2026, 1, 30),
                    evaluation_metrics={"mae": 1.0},
                    drift_status="healthy",
                    is_active=True,
                    action_source="ML_ENGINE",
                )
                db.add(run)
                db.flush()

            p_elev = Product(id=4, stock_code="SKU-ELEV", description="Elevated Item", is_active=True)
            db.add(p_elev)
            db.flush()
            db.add(Inventory(product_id=4, current_quantity=Decimal("10"), reserved_quantity=Decimal("0")))
            db.add(
                SupplierProduct(
                    supplier_id=1,
                    product_id=4,
                    purchase_price=Decimal("10.00"),
                    lead_time_days=5,
                    is_preferred=True,
                    is_active=True,
                )
            )
            # SKU-CRIT: projected=10, LT=5 (or 10), forecast=300 -> lead_time_demand >= 50 > 10 => CRITICAL
            crit_fc = db.execute(
                select(Forecast).where(
                    Forecast.product_id == 1,
                    Forecast.model_run_id == run.id,
                    Forecast.horizon_days == 30,
                )
            ).scalar_one_or_none()
            if crit_fc is not None:
                crit_fc.predicted_quantity = Decimal("300.0")
            else:
                db.add(
                    Forecast(
                        product_id=1,
                        model_run_id=run.id,
                        forecast_date=date(2026, 12, 5),
                        horizon_days=30,
                        predicted_quantity=Decimal("300.0"),
                        status_flag="normal",
                        action_source="API",
                    )
                )
            # SKU-ELEV: projected=10, LT=5, forecast=54 -> lead_time_demand=9.0 <= 10.0 < threshold=10.8 => ELEVATED
            for h_day, qty in ((7, "12.0"), (15, "27.0"), (30, "54.0"), (90, "162.0")):
                db.add(
                    Forecast(
                        product_id=4,
                        model_run_id=run.id,
                        forecast_date=date(2026, 12, 6),
                        horizon_days=h_day,
                        predicted_quantity=Decimal(qty),
                        status_flag="normal",
                        action_source="API",
                    )
                )
            db.commit()

        # 1. Finance Staff blocked (403)
        forbidden = self.client.post(
            "/api/v1/planner/refresh",
            json={"horizon_days": 30},
            headers={
                "X-NEXORA-Workspace": "finance_staff",
                "X-NEXORA-Demo-User": "demo_finance_staff",
            },
        )
        self.assertEqual(forbidden.status_code, 403)

        # 2. First refresh creates CRITICAL/ELEVATED alerts and skips SAFE/UNAVAILABLE
        r1 = self.client.post(
            "/api/v1/planner/refresh",
            json={"horizon_days": 30},
            headers={
                "X-NEXORA-Workspace": "purchase_manager",
                "X-NEXORA-Demo-User": "demo_purchase_manager",
            },
        )
        self.assertEqual(r1.status_code, 200)
        b1 = r1.json()
        self.assertEqual(b1["failures"], [])
        self.assertEqual(b1["evaluated_skus"], 4)
        self.assertEqual(b1["critical_risks"], 1)
        self.assertEqual(b1["elevated_risks"], 1)
        self.assertEqual(b1["safe_skus"], 1)
        self.assertEqual(b1["unavailable_skus"], 1)
        self.assertEqual(b1["alerts_created"], 2)
        self.assertEqual(b1["alerts_suppressed"], 0)
        self.assertEqual(b1["failures"], [])

        # 3. Repeated refresh suppresses duplicate active alerts
        r2 = self.client.post(
            "/api/v1/planner/refresh",
            json={"horizon_days": 30},
            headers={
                "X-NEXORA-Workspace": "inventory_staff",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        self.assertEqual(r2.status_code, 200)
        b2 = r2.json()
        self.assertEqual(b2["alerts_created"], 0)
        self.assertEqual(b2["alerts_suppressed"], 2)

        # 4. Workspace isolation on SYS-03 alerts
        pm_alerts = self.client.get(
            "/api/v1/alerts?source_module=predictive_planner",
            headers={
                "X-NEXORA-Workspace": "purchase_manager",
                "X-NEXORA-Demo-User": "demo_purchase_manager",
            },
        )
        self.assertEqual(pm_alerts.status_code, 200)
        self.assertEqual(pm_alerts.json()["total"], 2)
        for item in pm_alerts.json()["items"]:
            self.assertIn(item["severity"], ("CRITICAL", "ELEVATED"))
            self.assertEqual(item["source_module"], "predictive_planner")

        fin_alerts = self.client.get(
            "/api/v1/alerts?source_module=predictive_planner",
            headers={
                "X-NEXORA-Workspace": "finance_staff",
                "X-NEXORA-Demo-User": "demo_finance_staff",
            },
        )
        self.assertEqual(fin_alerts.status_code, 200)
        self.assertEqual(fin_alerts.json()["total"], 0)

        # 5. Per-SKU failure handling does not abort or corrupt other SKUs
        orig_eval = planner_service.evaluate_single_product

        def flaky_eval(db, *, product, **kwargs):
            if product.stock_code == "SKU-SAFE":
                raise RuntimeError("simulated failure")
            return orig_eval(db, product=product, **kwargs)

        with patch.object(planner_service, "evaluate_single_product", side_effect=flaky_eval):
            r3 = self.client.post(
                "/api/v1/planner/refresh",
                json={"horizon_days": 30},
                headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
            )
        self.assertEqual(r3.status_code, 200)
        b3 = r3.json()
        self.assertEqual(b3["evaluated_skus"], 3)
        self.assertEqual(b3["failures"], ["SKU-SAFE: simulated failure"])

    def test_m14_pagination_stable_ranking_filtering_and_lazy_unavailable_evaluation(self):
        from unittest.mock import patch
        from app.services.planner_service import planner_service

        # Page 1 (size 2) and Page 2 (size 2) must cover all 3 SKUs in stable urgency order
        p1 = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30&page=1&page_size=2",
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        self.assertEqual(p1.status_code, 200)
        b1 = p1.json()
        self.assertEqual(b1["total"], 3)
        self.assertEqual(b1["total_pages"], 2)
        self.assertEqual(len(b1["items"]), 2)

        p2 = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30&page=2&page_size=2",
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        self.assertEqual(p2.status_code, 200)
        b2 = p2.json()
        self.assertEqual(len(b2["items"]), 1)

        combined_codes = [i["stock_code"] for i in b1["items"]] + [i["stock_code"] for i in b2["items"]]
        self.assertEqual(len(combined_codes), 3)
        self.assertEqual(set(combined_codes), {"SKU-CRIT", "SKU-UNAVAIL", "SKU-SAFE"})

        # Filtered by risk_status=UNAVAILABLE and search
        unavail_resp = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30&risk_status=UNAVAILABLE&search=UNAVAIL",
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        self.assertEqual(unavail_resp.status_code, 200)
        self.assertEqual([i["stock_code"] for i in unavail_resp.json()["items"]], ["SKU-UNAVAIL"])

        # Empty results
        empty_resp = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30&search=NON_EXISTENT_SKU_XYZ",
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        self.assertEqual(empty_resp.status_code, 200)
        self.assertEqual(empty_resp.json()["total"], 0)
        self.assertEqual(empty_resp.json()["items"], [])
        self.assertEqual(empty_resp.json()["total_pages"], 1)

        # Verify off-page UNAVAILABLE SKUs do NOT trigger evaluate_single_product (page=2 only has SAFE)
        with patch.object(
            planner_service,
            "evaluate_single_product",
            wraps=planner_service.evaluate_single_product,
        ) as eval_spy:
            p2_only = self.client.get(
                "/api/v1/planner/recommendations?horizon_days=30&page=2&page_size=2",
                headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
            )
            self.assertEqual(p2_only.status_code, 200)
            evaluated_codes = [call.kwargs["product"].stock_code for call in eval_spy.call_args_list]
            self.assertNotIn("SKU-UNAVAIL", evaluated_codes)

if __name__ == "__main__":
    unittest.main()
