"""Fresh-clone bootstrap, demo-user initialization, M08 identity resolution, and idempotency tests."""

from __future__ import annotations

from decimal import Decimal
import os
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config
from fastapi import Header
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import require_destructive_mysql_test_url, settings
from app.core.provenance import RequestProvenance, get_request_provenance, normalize_workspace_header
from app.db.mysql_compat import ensure_mysql_min_version
from app.main import app
from app.models.customer import Customer
from app.models.demo_user import DemoUser
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.models.transaction import Transaction
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.repositories.lifecycle_repository import HybridLifecycleRepository, ProductLifecycleRecord
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS
from app.seeds import demo_init as demo_init_mod
from app.seeds.demo_init import ALLOW_PROTECTED_DEMO_INIT_ENV_VAR, run_demo_init, verify_target_database
from app.services.customer_service import WALK_IN_GUEST_REF
from app.services.demo_user_service import DEFAULT_DEMO_USERS, DemoUserService
from app.services.lifecycle_service import LifecycleService, lifecycle_service

BACKEND_DIR = Path(__file__).resolve().parent.parent
TEST_DB_URL = os.getenv("TEST_DATABASE_URL") or settings.TEST_DATABASE_URL


def test_ensure_default_demo_users_restores_missing_without_overwriting_existing():
    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE demo_users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "user_key VARCHAR(64) NOT NULL UNIQUE, "
                "display_name VARCHAR(120) NOT NULL, "
                "access_level VARCHAR(32) NOT NULL, "
                "assigned_workspace VARCHAR(32) NOT NULL, "
                "is_active BOOLEAN NOT NULL DEFAULT 1, "
                "created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )
        )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionLocal() as db:
        # Seed only one customized existing default user
        db.add(
            DemoUser(
                user_key="demo_store_manager",
                display_name="Custom Manager Label",
                access_level="store_manager",
                assigned_workspace="store_manager",
                is_active=True,
            )
        )
        db.commit()

        svc = DemoUserService()
        created, skipped = svc.ensure_default_demo_users(db)
        assert created == 3
        assert skipped == 1

        # Second run is a complete no-op
        created2, skipped2 = svc.ensure_default_demo_users(db)
        assert created2 == 0
        assert skipped2 == 4

        rows = list(db.execute(select(DemoUser).order_by(DemoUser.id.asc())).scalars().all())
        assert len(rows) == len(DEFAULT_DEMO_USERS)
        mgr = next(r for r in rows if r.user_key == "demo_store_manager")
        assert mgr.display_name == "Custom Manager Label"


def test_m08_cross_source_id_collision_and_stock_code_lookup(monkeypatch: pytest.MonkeyPatch):
    repo = HybridLifecycleRepository()
    repo.register_product(
        ProductLifecycleRecord(
            product_id=1012,
            stock_code="21685",
            description="Colliding ID SKU",
            category_name="Test",
            current_unit_price=Decimal("50.00"),
            currency_code="GBP",
            source_origin="uci_historical",
            is_active=True,
            current_quantity=Decimal("10.0000"),
            onboarded_date=None,
            catalog_created_date=None,
            first_observed_sales_date=None,
            lifecycle_stage="Decline",
            daily_sales={},
        )
    )
    repo.register_product(
        ProductLifecycleRecord(
            product_id=7,
            stock_code="10123G",
            description="ARMY CAMO WRAPPING TAPE",
            category_name="Gifts & Seasonal",
            current_unit_price=Decimal("119.00"),
            currency_code="INR",
            source_origin="operational",
            is_active=True,
            current_quantity=Decimal("150.0000"),
            onboarded_date=None,
            catalog_created_date=None,
            first_observed_sales_date=None,
            lifecycle_stage="Introduction",
            daily_sales={},
        )
    )
    repo.register_product(
        ProductLifecycleRecord(
            product_id=99,
            stock_code="21212",
            description="NUMERIC STOCK CODE SKU",
            category_name="Party & Stationery",
            current_unit_price=Decimal("89.00"),
            currency_code="INR",
            source_origin="operational",
            is_active=True,
            current_quantity=Decimal("25.0000"),
            onboarded_date=None,
            catalog_created_date=None,
            first_observed_sales_date=None,
            lifecycle_stage="Introduction",
            daily_sales={},
        )
    )

    assert repo.get_product("1012", lookup_by="auto").stock_code == "21685"
    assert repo.get_product("10123G", lookup_by="stock_code").stock_code == "10123G"
    assert repo.get_product("21212", lookup_by="stock_code").stock_code == "21212"
    assert repo.get_product("1012", lookup_by="stock_code") is None

    monkeypatch.setattr(lifecycle_service, "_repository", repo)

    def _prov(
        x_nexora_workspace: Optional[str] = Header(default="store_manager", alias="X-NEXORA-Workspace"),
        x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    ) -> RequestProvenance:
        return RequestProvenance(
            selected_workspace=normalize_workspace_header(x_nexora_workspace) or "store_manager",
            action_source="API",
            operator_ref="test",
            correlation_id=x_correlation_id or "corr-m08-id",
            demo_user_key="demo_store_manager",
        )

    app.dependency_overrides[get_request_provenance] = _prov
    try:
        client = TestClient(app)
        res_by_sku = client.get("/api/v1/intelligence/lifecycle/10123G?by=stock_code")
        assert res_by_sku.status_code == 200
        assert res_by_sku.json()["sku"]["stock_code"] == "10123G"

        res_numeric_sku = client.get("/api/v1/intelligence/lifecycle/21212?by=stock_code")
        assert res_numeric_sku.status_code == 200
        assert res_numeric_sku.json()["sku"]["stock_code"] == "21212"

        res_legacy_id = client.get("/api/v1/intelligence/lifecycle/1012")
        assert res_legacy_id.status_code == 200
        assert res_legacy_id.json()["sku"]["stock_code"] == "21685"
    finally:
        app.dependency_overrides.pop(get_request_provenance, None)


def test_demo_init_refuses_protected_nexora_db_before_any_seed_or_write(monkeypatch: pytest.MonkeyPatch):
    class _MockDialect:
        name = "mysql"

    class _MockBind:
        dialect = _MockDialect()

    class _MockResult:
        def __init__(self, db_name: str):
            self._db_name = db_name

        def scalar_one_or_none(self):
            return self._db_name

    class _MockSession:
        bind = _MockBind()

        def __init__(self, db_name: str):
            self._db_name = db_name

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *_args, **_kwargs):
            return _MockResult(self._db_name)

    monkeypatch.delenv(ALLOW_PROTECTED_DEMO_INIT_ENV_VAR, raising=False)
    seed_called = False

    def _fail_if_called(*_args, **_kwargs):
        nonlocal seed_called
        seed_called = True
        raise AssertionError("Seed function must not be called when protected DB is rejected.")

    monkeypatch.setattr(demo_init_mod, "_seed_system_bootstrap", _fail_if_called)

    with pytest.raises(RuntimeError, match="nexora_db"):
        run_demo_init(lambda: _MockSession("nexora_db"))
    assert seed_called is False

    # Non-protected DB is allowed without opt-in
    assert verify_target_database(_MockSession("nexora_test_db")) == "nexora_test_db"

    # Protected DB succeeds only with explicit opt-in
    assert verify_target_database(_MockSession("nexora_db"), allow_protected=True) == "nexora_db"
    monkeypatch.setenv(ALLOW_PROTECTED_DEMO_INIT_ENV_VAR, "1")
    assert verify_target_database(_MockSession("nexora_db")) == "nexora_db"


@pytest.mark.timeout(180)
@pytest.mark.skipif(
    not TEST_DB_URL,
    reason="TEST_DATABASE_URL is not configured; isolated MySQL fresh-clone test skipped.",
)
def test_mysql_fresh_clone_demo_init_and_idempotency():
    safe_url = require_destructive_mysql_test_url(TEST_DB_URL)
    engine = create_engine(safe_url, future=True)
    try:
        with engine.connect() as conn:
            ensure_mysql_min_version(conn)
            db_name = conn.execute(text("SELECT DATABASE()")).scalar_one()
            assert db_name == "nexora_test_db"

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option("sqlalchemy.url", safe_url)
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")

        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        # First run from clean migrated schema
        first_results = run_demo_init(SessionLocal, dry_run=False, with_intelligence=False)
        assert all(not r.conflicts for r in first_results), [r.conflicts for r in first_results]

        with SessionLocal() as db:
            demo_users = db.execute(select(func.count(DemoUser.id))).scalar_one()
            guest_count = db.execute(
                select(func.count(Customer.id)).where(Customer.uci_customer_ref == WALK_IN_GUEST_REF)
            ).scalar_one()
            priced_count = db.execute(
                select(func.count(Product.id)).where(Product.current_unit_price > 0)
            ).scalar_one()
            positive_inv_count = db.execute(
                select(func.count(Inventory.id)).where(Inventory.current_quantity > 0)
            ).scalar_one()
            supplier_count = db.execute(select(func.count(Supplier.id))).scalar_one()
            sp_count = db.execute(select(func.count(SupplierProduct.id))).scalar_one()
            po_count = db.execute(select(func.count(PurchaseOrder.id))).scalar_one()
            order_count = db.execute(select(func.count(Order.id))).scalar_one()
            op_tx_count = db.execute(
                select(func.count(Transaction.id)).where(Transaction.source_origin == "operational")
            ).scalar_one()

            assert demo_users == 4
            assert guest_count == 1
            assert priced_count == len(SHOWCASE_PRODUCTS)
            assert positive_inv_count >= 10
            assert supplier_count >= 5
            assert sp_count >= 10
            assert po_count >= 5
            assert order_count >= 5
            assert op_tx_count >= 3

            # Simulate user customization that second run must preserve
            mgr = db.execute(select(DemoUser).where(DemoUser.user_key == "demo_store_manager")).scalar_one()
            mgr.display_name = "Store Manager Custom"
            showcase = db.execute(select(Product).where(Product.stock_code == "10123G")).scalar_one()
            showcase.current_unit_price = Decimal("125.00")
            db.commit()

        # Second run must be idempotent and preserve user modifications
        second_results = run_demo_init(SessionLocal, dry_run=False, with_intelligence=False)
        assert all(not r.conflicts for r in second_results), [r.conflicts for r in second_results]

        with SessionLocal() as db:
            assert db.execute(select(func.count(DemoUser.id))).scalar_one() == 4
            assert db.execute(select(func.count(Product.id)).where(Product.current_unit_price > 0)).scalar_one() == len(SHOWCASE_PRODUCTS)
            assert db.execute(select(func.count(Order.id))).scalar_one() == order_count
            assert db.execute(
                select(DemoUser.display_name).where(DemoUser.user_key == "demo_store_manager")
            ).scalar_one() == "Store Manager Custom"
            assert db.execute(
                select(Product.current_unit_price).where(Product.stock_code == "10123G")
            ).scalar_one() == Decimal("125.00")
    finally:
        engine.dispose()
