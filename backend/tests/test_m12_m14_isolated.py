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
from app.models.category import Category
from app.models.demand import DailyDemandObservation
from app.models.forecasting import Forecast, ModelRun
from app.models.inventory import Inventory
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
            headers={"X-NEXORA-Workspace": "finance_staff"},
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
            headers={"X-NEXORA-Workspace": "finance_staff"},
        )
        self.assertEqual(resp.status_code, 403)

    def test_m14_recommendations_and_lead_time_integrity(self):
        resp = self.client.get(
            "/api/v1/planner/recommendations?horizon_days=30",
            headers={"X-NEXORA-Workspace": "purchase_manager"},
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


if __name__ == "__main__":
    unittest.main()
