"""Phase B Demo User Management & Workspace Authorization Tests."""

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
from app.models.finance import CreditNote, Invoice, InvoiceItem, Payment, Refund
from app.models.inventory import Inventory
from app.models.monitoring import Alert, AnomalyEvent
from app.models.order import Order, OrderFulfillment, OrderItem
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.returns import Return
from app.models.shipping import PackingSlip, Shipment
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.transaction import Transaction, TransactionItem

TEST_TABLES = [DemoUser.__table__, AuditLog.__table__]
DOMAIN_TEST_TABLES = [
    DemoUser.__table__,
    AuditLog.__table__,
    AuditOutbox.__table__,
    Category.__table__,
    Product.__table__,
    Inventory.__table__,
    Supplier.__table__,
    SupplierProduct.__table__,
    Customer.__table__,
    Order.__table__,
    OrderItem.__table__,
    OrderFulfillment.__table__,
    Transaction.__table__,
    TransactionItem.__table__,
    PurchaseOrder.__table__,
    PurchaseOrderItem.__table__,
    Return.__table__,
    Invoice.__table__,
    InvoiceItem.__table__,
    Payment.__table__,
    CreditNote.__table__,
    Refund.__table__,
    Shipment.__table__,
    PackingSlip.__table__,
    Alert.__table__,
    AnomalyEvent.__table__,
]


def _make_session(tables=TEST_TABLES):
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

    for tbl in tables:
        for col in tbl.columns:
            if col.primary_key and col.autoincrement:
                col.type = Integer()
            if col.server_default is not None:
                txt = str(getattr(col.server_default, "arg", ""))
                if "CURRENT_TIMESTAMP" in txt or "ON UPDATE" in txt:
                    col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
    Base.metadata.create_all(bind=engine, tables=tables)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_demo_user_crud_authz_last_admin_guard_and_sys02_audit():
    SessionLocal = _make_session()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)

        # 1. Listing seeds and returns the 4 default active demo users
        list_resp = client.get("/api/v1/demo-users?active_only=true")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 4
        sm_user = next(
            u for u in list_resp.json()["items"] if u["user_key"] == "demo_store_manager"
        )

        # 2. Non-store_manager cannot create demo users (403)
        forbid_create = client.post(
            "/api/v1/demo-users",
            json={"display_name": "Blocked User", "access_level": "inventory_staff"},
            headers={
                "X-NEXORA-Workspace": "inventory_staff",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        assert forbid_create.status_code == 403

        # 3. Spoofed workspace header mismatch rejected (403)
        spoof_resp = client.get(
            "/api/v1/reports?report_type=audit",
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        assert spoof_resp.status_code == 403

        # 4. Last active Store Manager cannot be deactivated (409)
        last_admin_deact = client.patch(
            f"/api/v1/demo-users/{sm_user['id']}/status",
            json={"is_active": False},
            headers={
                "X-NEXORA-Workspace": "store_manager",
                "X-NEXORA-Demo-User": "demo_store_manager",
            },
        )
        assert last_admin_deact.status_code == 409

        # 5. Create, edit, change access_level, deactivate, reactivate, and remove user
        sm_headers = {
            "X-NEXORA-Workspace": "store_manager",
            "X-NEXORA-Demo-User": "demo_store_manager",
        }
        c_resp = client.post(
            "/api/v1/demo-users",
            json={"display_name": "Warehouse Ops", "access_level": "inventory_staff"},
            headers=sm_headers,
        )
        assert c_resp.status_code == 201
        created = c_resp.json()

        u_resp = client.patch(
            f"/api/v1/demo-users/{created['id']}",
            json={"display_name": "Procurement Ops", "access_level": "purchase_manager"},
            headers=sm_headers,
        )
        assert u_resp.status_code == 200
        assert u_resp.json()["assigned_workspace"] == "purchase_manager"

        d_resp = client.patch(
            f"/api/v1/demo-users/{created['id']}/status",
            json={"is_active": False},
            headers=sm_headers,
        )
        assert d_resp.status_code == 200
        assert d_resp.json()["is_active"] is False

        # Inactive demo user is rejected with 403
        inactive_call = client.get(
            "/api/v1/reports?report_type=audit",
            headers={
                "X-NEXORA-Workspace": "purchase_manager",
                "X-NEXORA-Demo-User": created["user_key"],
            },
        )
        assert inactive_call.status_code == 403

        r_resp = client.patch(
            f"/api/v1/demo-users/{created['id']}/status",
            json={"is_active": True},
            headers=sm_headers,
        )
        assert r_resp.status_code == 200
        assert r_resp.json()["is_active"] is True

        del_resp = client.delete(
            f"/api/v1/demo-users/{created['id']}",
            headers=sm_headers,
        )
        assert del_resp.status_code == 204

        # 6. Verify SYS-02 audit_logs recorded all lifecycle actions
        with SessionLocal() as db:
            actions = set(db.execute(select(AuditLog.action)).scalars().all())
        assert {
            "DEMO_USER_CREATED",
            "DEMO_USER_ACCESS_CHANGED",
            "DEMO_USER_DEACTIVATED",
            "DEMO_USER_REACTIVATED",
            "DEMO_USER_REMOVED",
        }.issubset(actions)
    finally:
        app.dependency_overrides.clear()


def _seed_authz_users(SessionLocal) -> None:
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
            DemoUser(
                user_key="demo_inactive",
                display_name="Inactive User",
                access_level="finance_staff",
                assigned_workspace="finance_staff",
                is_active=False,
            ),
        ])
        db.commit()


def test_seven_hardened_routes_enforce_demo_user_and_reject_bypass():
    SessionLocal = _make_session(DOMAIN_TEST_TABLES)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    _seed_authz_users(SessionLocal)

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        protected_routes = [
            ("GET", "/api/v1/alerts", None, 200),
            ("GET", "/api/v1/intelligence/anomalies", None, 200),
            ("GET", "/api/v1/invoices", None, 200),
            ("GET", "/api/v1/inventory", None, 200),
            ("GET", "/api/v1/purchase-orders", None, 200),
            ("GET", "/api/v1/returns", None, 200),
            ("POST", "/api/v1/simulator/calculate", {"product_id": 99999}, 404),
        ]

        for method, path, body, _expected_ok in protected_routes:
            # 1. Missing X-NEXORA-Demo-User -> 403
            r_missing = client.request(
                method, path, json=body, headers={"X-NEXORA-Workspace": "store_manager"}
            )
            assert r_missing.status_code == 403, f"{path} allowed missing demo user"

            # 2. Unknown X-NEXORA-Demo-User -> 403
            r_unknown = client.request(
                method,
                path,
                json=body,
                headers={"X-NEXORA-Workspace": "store_manager", "X-NEXORA-Demo-User": "unknown_user"},
            )
            assert r_unknown.status_code == 403, f"{path} allowed unknown demo user"

            # 3. Inactive X-NEXORA-Demo-User -> 403
            r_inactive = client.request(
                method,
                path,
                json=body,
                headers={"X-NEXORA-Workspace": "finance_staff", "X-NEXORA-Demo-User": "demo_inactive"},
            )
            assert r_inactive.status_code == 403, f"{path} allowed inactive demo user"

            # 4. Spoofed workspace mismatch -> 403
            r_spoof = client.request(
                method,
                path,
                json=body,
                headers={
                    "X-NEXORA-Workspace": "store_manager",
                    "X-NEXORA-Demo-User": "demo_inventory_staff",
                },
            )
            assert r_spoof.status_code == 403, f"{path} allowed spoofed workspace"

        # 5. Unauthorized role mutation (inventory_staff cannot update finance settings) -> 403
        r_forbid_mut = client.put(
            "/api/v1/settings/finance",
            json={"default_tax_rate": "18.00"},
            headers={
                "X-NEXORA-Workspace": "inventory_staff",
                "X-NEXORA-Demo-User": "demo_inventory_staff",
            },
        )
        assert r_forbid_mut.status_code == 403

        # 6. Positive check: valid active demo user reaches expected downstream endpoint response
        for method, path, body, expected_status in protected_routes:
            r_valid = client.request(
                method,
                path,
                json=body,
                headers={
                    "X-NEXORA-Workspace": "store_manager",
                    "X-NEXORA-Demo-User": "demo_store_manager",
                },
            )
            assert r_valid.status_code == expected_status, (
                f"{path} expected {expected_status}, got {r_valid.status_code}: {r_valid.text}"
            )
    finally:
        app.dependency_overrides.clear()


def test_four_newly_hardened_routes_enforce_demo_user_and_reject_bypass():
    SessionLocal = _make_session(DOMAIN_TEST_TABLES)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    _seed_authz_users(SessionLocal)

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        protected_routes = [
            ("POST", "/api/v1/categories", {"name": "Hardened Cat", "description": "Authz"}, 201),
            ("POST", "/api/v1/suppliers", {"supplier_name": "Hardened Vendor", "lead_time_days": 5}, 201),
            (
                "POST",
                "/api/v1/sales",
                {
                    "customer_id": 99999,
                    "items": [{"product_id": 99999, "quantity": "1", "unit_price": "10.00"}],
                },
                404,
            ),
            (
                "POST",
                "/api/v1/shipping",
                {"order_id": 99999, "items": [{"order_item_id": 99999, "quantity": "1"}]},
                404,
            ),
        ]

        for method, path, body, _expected_ok in protected_routes:
            assert (
                client.request(
                    method, path, json=body, headers={"X-NEXORA-Workspace": "store_manager"}
                ).status_code
                == 403
            ), f"{path} allowed missing demo user"
            assert (
                client.request(
                    method,
                    path,
                    json=body,
                    headers={"X-NEXORA-Workspace": "store_manager", "X-NEXORA-Demo-User": "unknown_user"},
                ).status_code
                == 403
            ), f"{path} allowed unknown demo user"
            assert (
                client.request(
                    method,
                    path,
                    json=body,
                    headers={"X-NEXORA-Workspace": "finance_staff", "X-NEXORA-Demo-User": "demo_inactive"},
                ).status_code
                == 403
            ), f"{path} allowed inactive demo user"
            assert (
                client.request(
                    method,
                    path,
                    json=body,
                    headers={
                        "X-NEXORA-Workspace": "store_manager",
                        "X-NEXORA-Demo-User": "demo_inventory_staff",
                    },
                ).status_code
                == 403
            ), f"{path} allowed spoofed workspace"

        sm_headers = {
            "X-NEXORA-Workspace": "store_manager",
            "X-NEXORA-Demo-User": "demo_store_manager",
        }

        # Positive checks on all 4 newly hardened modules
        cat_create = client.post(
            "/api/v1/categories",
            json={"name": "Hardened Cat", "description": "Authz"},
            headers=sm_headers,
        )
        assert cat_create.status_code == 201
        cat_id = cat_create.json()["id"]
        assert (
            client.put(
                f"/api/v1/categories/{cat_id}",
                json={"name": "Hardened Cat Updated", "description": "Authz"},
                headers=sm_headers,
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/categories/{cat_id}/status",
                json={"is_active": False},
                headers=sm_headers,
            ).status_code
            == 200
        )

        sup_create = client.post(
            "/api/v1/suppliers",
            json={"supplier_name": "Hardened Vendor", "lead_time_days": 5},
            headers=sm_headers,
        )
        assert sup_create.status_code == 201
        sup_id = sup_create.json()["id"]
        assert (
            client.put(
                f"/api/v1/suppliers/{sup_id}",
                json={"supplier_name": "Hardened Vendor Updated", "lead_time_days": 7},
                headers=sm_headers,
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/suppliers/{sup_id}/status",
                json={"is_active": False},
                headers=sm_headers,
            ).status_code
            == 200
        )

        # Sales & Shipping reach service layer inside `with db.begin():` -> 404 on missing FK
        sale_resp = client.post(
            "/api/v1/sales",
            json={
                "customer_id": 99999,
                "items": [{"product_id": 99999, "quantity": "1", "unit_price": "10.00"}],
            },
            headers=sm_headers,
        )
        assert sale_resp.status_code == 404

        ship_resp = client.post(
            "/api/v1/shipping",
            json={"order_id": 99999, "items": [{"order_item_id": 99999, "quantity": "1"}]},
            headers=sm_headers,
        )
        assert ship_resp.status_code == 404
    finally:
        app.dependency_overrides.clear()
