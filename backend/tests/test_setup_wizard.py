"""Tests for MySQL First-Time Setup Wizard & DB-unavailable 503 handling."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.routes.setup import require_local_setup_access
from app.db.session import get_db
from app.main import app
from app.services import setup_service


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

    # Configure writes .env without returning password
    monkeypatch.setattr(setup_service, "_connect_mysql", lambda *a, **k: FakeConn(exists=True))
    cfg = client.post(
        "/api/v1/setup/configure",
        json={"host": "localhost", "port": 3306, "user": "root", "password": "p@ss#1", "database_name": "nexora"},
    )
    assert cfg.status_code == 200
    assert "p@ss#1" not in cfg.text
    assert env_path.exists()
    assert "DB_NAME=nexora" in env_path.read_text(encoding="utf-8")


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
