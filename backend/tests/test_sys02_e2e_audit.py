"""End-to-end SYS-02 Phase A audit integration tests (M01-M04, M11, outbox worker, lifespan)."""

from decimal import Decimal
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog, AuditOutbox
from app.models.category import Category
from app.models.customer import Customer
from app.models.demo_user import DemoUser
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.transaction import Transaction, TransactionItem
from app.services.audit_service import outbox_worker

TEST_TABLES = [
    Category.__table__,
    Product.__table__,
    Inventory.__table__,
    Supplier.__table__,
    SupplierProduct.__table__,
    Customer.__table__,
    Transaction.__table__,
    TransactionItem.__table__,
    PurchaseOrder.__table__,
    PurchaseOrderItem.__table__,
    AuditLog.__table__,
    AuditOutbox.__table__,
    DemoUser.__table__,
]


def _build_sqlite_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine,
        "connect",
        lambda dbapi_conn, _rec: dbapi_conn.create_function(
            "IF", 3, lambda cond, t_val, f_val: t_val if cond else f_val, deterministic=True
        ),
    )
    from sqlalchemy import Integer, text as sa_text
    from sqlalchemy.schema import DefaultClause

    for tbl in TEST_TABLES:
        for col in tbl.columns:
            if col.primary_key and col.autoincrement:
                col.type = Integer()
            if col.server_default is not None:
                txt = str(getattr(col.server_default, "arg", ""))
                if "CURRENT_TIMESTAMP" in txt or "ON UPDATE" in txt:
                    col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
    Base.metadata.create_all(bind=engine, tables=TEST_TABLES)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_sys02_e2e_mutations_outbox_delivery_idempotency_and_workspace_isolation():
    SessionLocal = _build_sqlite_session()

    with SessionLocal() as db:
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
        ])
        db.commit()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        sm_headers = {
            "X-NEXORA-Workspace": "store_manager",
            "X-NEXORA-Demo-User": "demo_store_manager",
            "X-Operator-Ref": "tester-1",
        }

        # 1. Category creation (Tier 2)
        cat_resp = client.post(
            "/api/v1/categories",
            json={"name": "Electronics", "description": "Tech"},
            headers=sm_headers,
        )
        assert cat_resp.status_code == 201

        # 2. Product creation, update, and deactivation (Tier 2)
        prod_resp = client.post(
            "/api/v1/products",
            json={
                "stock_code": "SYS02-SKU-1",
                "description": "Audit Test Widget",
                "base_uom": "UNIT",
                "current_unit_price": "25.00",
            },
            headers=sm_headers,
        )
        assert prod_resp.status_code == 201
        pid = prod_resp.json()["id"]

        upd_resp = client.put(
            f"/api/v1/products/{pid}",
            json={
                "stock_code": "SYS02-SKU-1",
                "description": "Audit Test Widget Updated",
                "base_uom": "UNIT",
                "current_unit_price": "30.00",
            },
            headers=sm_headers,
        )
        assert upd_resp.status_code == 200

        deact_resp = client.patch(
            f"/api/v1/products/{pid}/status",
            json={"is_active": False},
            headers=sm_headers,
        )
        assert deact_resp.status_code == 200

        # 3. Supplier creation (Tier 2)
        sup_resp = client.post(
            "/api/v1/suppliers",
            json={"supplier_name": "Audit Supplier", "lead_time_days": 5},
            headers=sm_headers,
        )
        assert sup_resp.status_code == 201

        # 4. Customer creation (Tier 2)
        cust_resp = client.post(
            "/api/v1/customers",
            json={
                "customer_name": "Audit Customer",
                "billing_address": "123 Audit St",
                "city": "Bengaluru",
                "postal_code": "560001",
                "email": "cust@example.com",
            },
            headers=sm_headers,
        )
        assert cust_resp.status_code == 201

        # 5. Outbox worker drains Tier 2 rows into audit_logs
        batch_1 = outbox_worker.process_batch(SessionLocal, batch_size=50)
        assert batch_1.delivered >= 6
        assert batch_1.claimed == batch_1.delivered

        # 6. Retry / second batch does not duplicate audit_logs
        batch_2 = outbox_worker.process_batch(SessionLocal, batch_size=50)
        assert batch_2.claimed == 0

        # 7. SYS-02 audit report returns PRODUCT_DEACTIVATED & other events for store_manager
        audit_resp = client.get("/api/v1/reports?report_type=audit&limit=50", headers=sm_headers)
        assert audit_resp.status_code == 200
        actions = {row["action"] for row in audit_resp.json()["items"]}
        assert "PRODUCT_CREATED" in actions
        assert "PRODUCT_UPDATED" in actions
        assert "PRODUCT_DEACTIVATED" in actions
        assert "SUPPLIER_CREATED" in actions
        assert "CUSTOMER_CREATED" in actions

        # 8. Workspace isolation: non-store_manager blocked on report_type=audit
        forbidden = client.get(
            "/api/v1/reports?report_type=audit",
            headers={
                "X-NEXORA-Workspace": "inventory_staff",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_lifespan_starts_and_stops_outbox_worker_cleanly():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
