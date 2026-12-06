"""Tests for MySQL First-Time Setup Wizard & DB-unavailable 503 handling."""

import os
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.routes.setup import require_local_setup_access
from app.db.session import get_db
from app.main import app
from app.services import setup_service
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


def test_setup_status_and_503_when_db_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(setup_service, "ENV_FILE_PATH", tmp_path / ".env")
    monkeypatch.setattr(
        setup_service,
        "_connect_mysql",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("MySQL down")),
    )

    client = TestClient(app)
    res = client.get("/api/v1/setup/status")
    assert res.status_code == 200
    body = res.json()
    assert body["needs_setup"] is True
    assert body["db_reachable"] is False
    assert "password" not in body

    def _failing_db():
        raise OperationalError("SELECT 1", {}, Exception("Can't connect to MySQL"))

    app.dependency_overrides[get_db] = _failing_db
    try:
        r503 = client.get("/api/v1/customers")
        assert r503.status_code == 503
        assert "setup wizard" in r503.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_setup_create_database_requires_confirmation_and_configure_writes_env(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    monkeypatch.setattr(setup_service, "ENV_FILE_PATH", env_path)

    executed_sql = []

    class FakeCursor:
        def __init__(self, exists: bool):
            self._exists = exists
            self._last = None

        def execute(self, sql, params=None):
            executed_sql.append(sql)
            if "SELECT VERSION()" in sql:
                self._last = ("8.0.36",)
            elif "INFORMATION_SCHEMA.SCHEMATA" in sql:
                self._last = ("nexora",) if self._exists else None

        def fetchone(self):
            return self._last

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeConn:
        def __init__(self, exists: bool):
            self._exists = exists

        def cursor(self):
            return FakeCursor(self._exists)

        def commit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(setup_service, "_connect_mysql", lambda *a, **k: FakeConn(exists=False))
    client = TestClient(app)

    # Requires explicit confirmation
    no_conf = client.post(
        "/api/v1/setup/create-database",
        json={"host": "localhost", "port": 3306, "user": "root", "password": "p@ss#1", "database_name": "nexora", "confirm_create": False},
    )
    assert no_conf.status_code == 409

    # With confirmation -> creates DB
    ok_create = client.post(
        "/api/v1/setup/create-database",
        json={"host": "localhost", "port": 3306, "user": "root", "password": "p@ss#1", "database_name": "nexora", "confirm_create": True},
    )
    assert ok_create.status_code == 200
    assert ok_create.json()["created"] is True
    assert any("CREATE DATABASE `nexora`" in s for s in executed_sql)

    # Configure writes .env without returning password (restore global settings/env afterward)
    from app.core.config import settings
    orig_settings = (
        settings.DB_HOST,
        settings.DB_PORT,
        settings.DB_USER,
        settings.DB_PASSWORD,
        settings.DB_NAME,
    )
    orig_env = {k: os.environ.get(k) for k in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")}
    try:
        monkeypatch.setattr(setup_service, "_connect_mysql", lambda *a, **k: FakeConn(exists=True))
        cfg = client.post(
            "/api/v1/setup/configure",
            json={"host": "localhost", "port": 3306, "user": "root", "password": "p@ss#1", "database_name": "nexora"},
        )
        assert cfg.status_code == 200
        assert "p@ss#1" not in cfg.text
        assert env_path.exists()
        assert "DB_NAME=nexora" in env_path.read_text(encoding="utf-8")
    finally:
        (
            settings.DB_HOST,
            settings.DB_PORT,
            settings.DB_USER,
            settings.DB_PASSWORD,
            settings.DB_NAME,
        ) = orig_settings
        for k, v in orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        setup_service.reset_engine()


def test_setup_rejects_non_local_clients():
    from starlette.requests import Request
    from fastapi import HTTPException

    scope = {"type": "http", "client": ("10.20.30.40", 12345), "headers": []}
    req = Request(scope)
    try:
        require_local_setup_access(req)
        assert False, "Expected 403 for non-local host"
    except HTTPException as exc:
        assert exc.status_code == 403


def test_uci_baseline_init_empty_complete_partial_and_repeated(
    tmp_path, monkeypatch, sqlite_session_factory
):
    from sqlalchemy import func, select
    from app.models import AuditOutbox, Inventory, Product

    csv_file = tmp_path / "uci_baseline.csv"
    csv_file.write_text(
        "StockCode,Description\n"
        "SKU-101,First Item\n"
        "SKU-102,Second Item\n"
        "BANK CHARGES,Bank Charges\n",
        encoding="utf-8",
    )

    # 1. Empty products table -> initializes UCI baseline
    with sqlite_session_factory() as db:
        with db.begin():
            res1 = setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
        assert res1 == {"status": "seeded", "created": 2, "skipped": 0, "excluded": 1}
        assert db.execute(select(func.count(Product.id))).scalar_one() == 2
        assert db.execute(select(func.count(Inventory.id))).scalar_one() == 2
        assert db.execute(select(func.count(AuditOutbox.id))).scalar_one() == 2

    # 2. Repeated run (plus an operational product) -> skips without duplicating
    with sqlite_session_factory() as db:
        with db.begin():
            db.add(Product(stock_code="OP-ONLY", description="Operational Item", is_uci_baseline=False))
            res2 = setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
        assert res2 == {"status": "already_complete", "created": 0, "skipped": 2, "excluded": 0}
        assert db.execute(select(func.count(Product.id))).scalar_one() == 3
        assert db.execute(select(func.count(Inventory.id))).scalar_one() == 2
        assert db.execute(select(func.count(AuditOutbox.id))).scalar_one() == 2

    # 3. Partial UCI baseline (missing expected SKU) -> stops with RuntimeError
    partial_csv = tmp_path / "uci_partial.csv"
    partial_csv.write_text(
        "StockCode,Description\n"
        "SKU-101,First Item\n"
        "SKU-102,Second Item\n"
        "SKU-103,Third Item\n",
        encoding="utf-8",
    )
    with sqlite_session_factory() as db:
        try:
            setup_service.ensure_uci_baseline_initialized(db, csv_path=partial_csv)
            assert False, "Expected RuntimeError for partial UCI baseline"
        except RuntimeError as exc:
            assert "unexpected database state" in str(exc).lower()
            assert "missing_codes=1" in str(exc)

    # 4. run_migrations() invokes ensure_uci_baseline_initialized once after verify.verified
    called = []
    monkeypatch.setattr(setup_service.command, "upgrade", lambda *a, **k: None)
    monkeypatch.setattr(setup_service, "reset_engine", lambda: None)
    monkeypatch.setattr(
        setup_service,
        "verify_database",
        lambda: setup_service.VerifyDatabaseResponse(
            verified=True,
            table_count=44,
            current_revision="0007_shipping",
            head_revision="0007_shipping",
            missing_core_tables=[],
            message="Verified",
        ),
    )
    monkeypatch.setattr(
        setup_service,
        "ensure_uci_baseline_initialized",
        lambda: called.append(1) or {"status": "already_complete", "created": 0, "skipped": 5105, "excluded": 0},
    )
    monkeypatch.setattr(setup_service, "ensure_guest_customer_initialized", lambda: None)
    mig = setup_service.run_migrations()
    assert mig.migrated is True
    assert len(called) == 1
    assert "5105 products" in mig.message


def test_uci_baseline_init_rejects_mismatched_skus_missing_inventory_and_missing_audit(
    tmp_path, sqlite_session_factory
):
    from sqlalchemy import delete, select
    from app.models import AuditOutbox, Inventory, Product

    csv_file = tmp_path / "uci_baseline.csv"
    csv_file.write_text(
        "StockCode,Description\n"
        "SKU-101,First Item\n"
        "SKU-102,Second Item\n",
        encoding="utf-8",
    )

    # Matching count (2) of is_uci_baseline=True rows, but wrong stock_code membership
    with sqlite_session_factory() as db:
        with db.begin():
            p1 = Product(stock_code="SKU-101", description="First Item", is_uci_baseline=True)
            p_wrong = Product(stock_code="WRONG-999", description="Wrong SKU", is_uci_baseline=True)
            db.add_all([p1, p_wrong])
            db.flush()
            db.add_all([Inventory(product_id=p1.id), Inventory(product_id=p_wrong.id)])
        try:
            setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
            assert False, "Expected RuntimeError for mismatched baseline stock_code membership"
        except RuntimeError as exc:
            assert "missing_codes=1" in str(exc)
            assert "unexpected_codes=1" in str(exc)

    # Seed cleanly, then remove 1 inventory row -> rejected
    with sqlite_session_factory() as db:
        with db.begin():
            db.execute(delete(Inventory))
            db.execute(delete(Product))
        with db.begin():
            setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
        with db.begin():
            p102 = db.execute(select(Product).where(Product.stock_code == "SKU-102")).scalar_one()
            db.execute(delete(Inventory).where(Inventory.product_id == p102.id))
        try:
            setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
            assert False, "Expected RuntimeError for missing baseline inventory"
        except RuntimeError as exc:
            assert "missing_uci_inventory=1" in str(exc)

        # Restore inventory, remove 1 audit_outbox row -> rejected
        db.rollback()
        with db.begin():
            db.add(Inventory(product_id=p102.id))
            db.execute(delete(AuditOutbox).where(AuditOutbox.id == db.execute(select(AuditOutbox.id).limit(1)).scalar_one()))
        try:
            setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
            assert False, "Expected RuntimeError for missing baseline audit"
        except RuntimeError as exc:
            assert "missing_uci_audit=1" in str(exc)


def test_uci_baseline_init_rejects_unexpected_operational_only_and_migrate_returns_500(
    tmp_path, monkeypatch, sqlite_session_factory
):
    from app.models import Product

    csv_file = tmp_path / "uci_baseline.csv"
    csv_file.write_text("StockCode,Description\nSKU-101,First Item\n", encoding="utf-8")

    with sqlite_session_factory() as db:
        with db.begin():
            db.add(Product(stock_code="CUSTOM-1", description="Custom SKU", is_uci_baseline=False))
        try:
            setup_service.ensure_uci_baseline_initialized(db, csv_path=csv_file)
            assert False, "Expected RuntimeError for unexpected non-empty products table"
        except RuntimeError as exc:
            assert "unexpected database state" in str(exc).lower()
            assert "total_products=1" in str(exc)

    monkeypatch.setattr(setup_service.command, "upgrade", lambda *a, **k: None)
    monkeypatch.setattr(setup_service, "reset_engine", lambda: None)
    monkeypatch.setattr(
        setup_service,
        "verify_database",
        lambda: setup_service.VerifyDatabaseResponse(
            verified=True,
            table_count=44,
            current_revision="0007_shipping",
            head_revision="0007_shipping",
            missing_core_tables=[],
            message="Verified",
        ),
    )
    monkeypatch.setattr(
        setup_service,
        "ensure_uci_baseline_initialized",
        lambda: (_ for _ in ()).throw(RuntimeError("Refusing automatic UCI baseline initialization: partial DB")),
    )
    client = TestClient(app)
    res = client.post("/api/v1/setup/migrate")
    assert res.status_code == 500
    assert "partial db" in res.json()["detail"].lower()
