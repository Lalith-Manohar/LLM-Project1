"""Focused M02 Supplier Management & DDR-01/DDR-07 tests."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditOutbox
from app.models.product import Product


def _sqlite_m02_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _do_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    with engine.begin() as conn:
        conn.execute(text(
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code VARCHAR(50) NOT NULL UNIQUE,
                description VARCHAR(255) NOT NULL,
                category_id INTEGER,
                base_uom VARCHAR(32) NOT NULL DEFAULT 'unit',
                allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0,
                current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                lifecycle_stage VARCHAR(32) NOT NULL DEFAULT 'Introduction',
                is_uci_baseline BOOLEAN NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_name VARCHAR(150) NOT NULL,
                contact_person VARCHAR(100),
                email VARCHAR(255),
                phone VARCHAR(50),
                address TEXT,
                lead_time_days INTEGER,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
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
        ))
        conn.execute(text(
            """
            CREATE TABLE audit_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                correlation_id VARCHAR(64),
                payload JSON NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 5,
                next_retry_at DATETIME,
                status VARCHAR(16) NOT NULL DEFAULT 'pending',
                last_error VARCHAR(500),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))

    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _client_with_db(SessionLocal: sessionmaker[Session]) -> TestClient:
    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app)


def test_m02_supplier_crud_rollover_preferred_and_ddr01_lead_time():
    SessionLocal = _sqlite_m02_session_factory()
    with SessionLocal() as s, s.begin():
        p = Product(stock_code="SUP-SKU-1", description="Widget A")
        s.add(p)
        s.flush()
        pid = p.id

    client = _client_with_db(SessionLocal)
    try:
        # Invalid lead_time_days <= 0 -> 422
        bad = client.post("/api/v1/suppliers", json={"supplier_name": "Bad", "lead_time_days": 0})
        assert bad.status_code == 422

        # Create 2 suppliers
        r1 = client.post(
            "/api/v1/suppliers",
            json={"supplier_name": "Alpha Supply", "contact_person": "Asha", "lead_time_days": 10},
            headers={"X-NEXORA-Workspace": "Purchase Manager"},
        )
        assert r1.status_code == 201
        s1 = r1.json()["id"]

        r2 = client.post(
            "/api/v1/suppliers",
            json={"supplier_name": "Beta Supply"},
            headers={"X-NEXORA-Workspace": "Purchase Manager"},
        )
        assert r2.status_code == 201
        s2 = r2.json()["id"]

        # DDR-01 before any mapping: supplier_default for s1, UNAVAILABLE for s2
        lt_s1 = client.get(f"/api/v1/suppliers/lead-time/{pid}?supplier_id={s1}")
        assert lt_s1.json() == {"product_id": pid, "supplier_id": s1, "lead_time_days": 10, "source": "supplier_default"}
        lt_s2 = client.get(f"/api/v1/suppliers/lead-time/{pid}?supplier_id={s2}")
        assert lt_s2.json() == {"product_id": pid, "supplier_id": s2, "lead_time_days": None, "source": "UNAVAILABLE"}

        # Map product to s1 as preferred with product-level lead time 4
        m1 = client.post(
            f"/api/v1/suppliers/{s1}/products",
            json={"product_id": pid, "purchase_price": "120.00", "lead_time_days": 4, "is_preferred": True},
        )
        assert m1.status_code == 201
        m1_id = m1.json()["id"]

        # DDR-01 resolves supplier_product = 4
        lt_pref = client.get(f"/api/v1/suppliers/lead-time/{pid}")
        assert lt_pref.json()["lead_time_days"] == 4
        assert lt_pref.json()["source"] == "supplier_product"

        # Rollover update closes m1 and creates active m2
        upd = client.put(
            f"/api/v1/suppliers/{s1}/products/{m1_id}",
            json={"purchase_price": "135.50", "lead_time_days": 6, "is_preferred": True},
        )
        assert upd.status_code == 200
        assert upd.json()["id"] != m1_id
        assert upd.json()["purchase_price"] == "135.50"

        hist = client.get(f"/api/v1/suppliers/{s1}/products?include_inactive=true").json()
        assert len(hist) == 2
        assert sum(1 for row in hist if row["is_active"]) == 1

        # Mapping s2 as preferred clears s1's preferred flag
        m2 = client.post(
            f"/api/v1/suppliers/{s2}/products",
            json={"product_id": pid, "purchase_price": "115.00", "is_preferred": True},
        )
        assert m2.status_code == 201
        s1_active = client.get(f"/api/v1/suppliers/{s1}/products").json()
        assert s1_active[0]["is_preferred"] is False

        # Soft deactivate s2 blocks new mappings (409)
        deact = client.patch(f"/api/v1/suppliers/{s2}/status", json={"is_active": False})
        assert deact.status_code == 200
        assert deact.json()["is_active"] is False
        blocked = client.post(
            f"/api/v1/suppliers/{s2}/products",
            json={"product_id": pid, "purchase_price": "99.00"},
        )
        assert blocked.status_code == 409

        # Audit outbox recorded events
        with SessionLocal() as s:
            assert len(s.execute(select(AuditOutbox)).scalars().all()) >= 5
    finally:
        app.dependency_overrides.clear()
