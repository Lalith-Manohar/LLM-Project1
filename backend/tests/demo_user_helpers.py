"""Shared DemoUser fixture & TestClient helper for pre-Phase-B legacy test suites.

NOTE: Do NOT use this in Phase B authorization tests (`test_phase_b_demo_users.py`),
which must test raw `TestClient(app)` without automatic demo-user header injection.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Integer, create_engine, select, text as sa_text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import DefaultClause

from app.models.demo_user import DemoUser

WORKSPACE_TO_DEMO_USER: dict[str, str] = {
    "store_manager": "demo_store_manager",
    "store manager": "demo_store_manager",
    "store manager (admin)": "demo_store_manager",
    "inventory_staff": "demo_inventory_staff",
    "inventory staff": "demo_inventory_staff",
    "purchase_manager": "demo_purchase_manager",
    "purchase manager": "demo_purchase_manager",
    "finance_staff": "demo_finance_staff",
    "finance staff": "demo_finance_staff",
}

DEFAULT_DEMO_USERS = [
    ("demo_store_manager", "Store Manager (Admin)", "store_manager", "store_manager"),
    ("demo_inventory_staff", "Inventory Staff", "inventory_staff", "inventory_staff"),
    ("demo_purchase_manager", "Purchase Manager", "purchase_manager", "purchase_manager"),
    ("demo_finance_staff", "Finance Staff", "finance_staff", "finance_staff"),
]


def _create_demo_users_table_sqlite(engine: Any) -> None:
    for col in DemoUser.__table__.columns:
        if col.primary_key and col.autoincrement:
            col.type = Integer()
        if col.server_default is not None:
            txt = str(getattr(col.server_default, "arg", ""))
            if "CURRENT_TIMESTAMP" in txt or "ON UPDATE" in txt:
                col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
    DemoUser.__table__.create(bind=engine, checkfirst=True)


def ensure_demo_users(session_factory: sessionmaker) -> None:
    """Create demo_users table if needed and seed the 4 active default demo users."""
    engine = session_factory.kw.get("bind")
    if engine is not None:
        _create_demo_users_table_sqlite(engine)
    with session_factory() as db:
        seed_demo_users_in_session(db)


def seed_demo_users_in_session(db: Session) -> None:
    """Idempotently insert the 4 default active demo users into an open Session."""
    existing = set(db.execute(select(DemoUser.user_key)).scalars().all())
    added = False
    for user_key, display_name, access_level, assigned_workspace in DEFAULT_DEMO_USERS:
        if user_key not in existing:
            db.add(
                DemoUser(
                    user_key=user_key,
                    display_name=display_name,
                    access_level=access_level,
                    assigned_workspace=assigned_workspace,
                    is_active=True,
                )
            )
            added = True
    if added:
        db.commit()


def make_demo_user_db_override():
    """Return a FastAPI get_db override backed by an in-memory SQLite DemoUser table."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _create_demo_users_table_sqlite(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionLocal() as db:
        seed_demo_users_in_session(db)

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    return _override_get_db


class LegacyAuthorizedTestClient(TestClient):
    """TestClient subclass that attaches matching X-NEXORA-Demo-User headers for legacy tests."""

    def request(self, method: str, url: Any, **kwargs: Any):  # type: ignore[override]
        raw_headers = dict(kwargs.get("headers") or {})
        lower_keys = {k.lower(): k for k in raw_headers}
        if "x-nexora-demo-user" not in lower_keys:
            ws_key = lower_keys.get("x-nexora-workspace")
            if ws_key is not None:
                ws_val = str(raw_headers[ws_key]).strip().lower()
                demo_key = WORKSPACE_TO_DEMO_USER.get(ws_val)
                if demo_key is not None:
                    raw_headers["X-NEXORA-Demo-User"] = demo_key
            else:
                raw_headers["X-NEXORA-Demo-User"] = "demo_store_manager"
        kwargs["headers"] = raw_headers
        return super().request(method, url, **kwargs)
