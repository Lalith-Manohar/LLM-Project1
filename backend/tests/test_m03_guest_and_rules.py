"""M03 Customer Management extended tests: guest customer, filters, sorting, audit, spending."""

from datetime import date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditOutbox
from app.models.finance import Invoice
from app.models.transaction import Transaction
from app.services.customer_service import (
    WALK_IN_GUEST_REF,
    ensure_guest_customer_initialized,
)


def _sqlite_m03_session_factory() -> sessionmaker[Session]:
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
        for ddl in (
            """CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, uci_customer_ref VARCHAR(64), customer_name VARCHAR(150) NOT NULL, phone VARCHAR(50), email VARCHAR(255), billing_address TEXT NOT NULL, shipping_address TEXT, city VARCHAR(100) NOT NULL, state VARCHAR(100), postal_code VARCHAR(20) NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', is_active BOOLEAN NOT NULL DEFAULT 1, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL, order_id INTEGER, order_fulfillment_id INTEGER, customer_id INTEGER, uci_customer_ref VARCHAR(64), transaction_date DATETIME NOT NULL, country VARCHAR(100) NOT NULL DEFAULT 'India', transaction_type VARCHAR(20) NOT NULL DEFAULT 'standard', source_origin VARCHAR(20) NOT NULL DEFAULT 'operational', currency_code CHAR(3) NOT NULL DEFAULT 'INR', tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00, tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, total_amount NUMERIC(12, 2) NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'completed', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE invoices (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128), order_id INTEGER, order_fulfillment_id INTEGER UNIQUE, customer_id INTEGER NOT NULL, billing_snapshot JSON NOT NULL DEFAULT '{}', currency_code CHAR(3) NOT NULL DEFAULT 'INR', invoice_date DATE NOT NULL DEFAULT '2026-01-01', subtotal NUMERIC(12, 2) NOT NULL DEFAULT 0.00, tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00, tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00, grand_total NUMERIC(12, 2) NOT NULL, amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00, payment_status VARCHAR(24) NOT NULL DEFAULT 'unpaid', selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, idempotency_key VARCHAR(128) NOT NULL UNIQUE, correlation_id VARCHAR(64), payload JSON NOT NULL, retry_count INTEGER NOT NULL DEFAULT 0, max_retries INTEGER NOT NULL DEFAULT 5, next_retry_at DATETIME, status VARCHAR(16) NOT NULL DEFAULT 'pending', last_error VARCHAR(500), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_guest_customer_idempotent_init_and_protections():
    SessionLocal = _sqlite_m03_session_factory()
    with SessionLocal() as s, s.begin():
        g1 = ensure_guest_customer_initialized(s)
        g2 = ensure_guest_customer_initialized(s)
        assert g1.id == g2.id
        assert g1.uci_customer_ref == WALK_IN_GUEST_REF
        assert g1.is_active is True

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    try:
        # Cannot create duplicate walk-in guest
        dup = client.post(
            "/api/v1/customers",
            json={
                "uci_customer_ref": WALK_IN_GUEST_REF,
                "customer_name": "Fake Guest",
                "billing_address": "123 Street",
                "city": "Bengaluru",
                "postal_code": "560001",
                "country": "India",
            },
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert dup.status_code == 409

        # Cannot deactivate walk-in guest
        deact = client.patch(
            f"/api/v1/customers/{g1.id}/status",
            json={"is_active": False},
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert deact.status_code == 409

        # Cannot rename walk-in guest
        rename = client.put(
            f"/api/v1/customers/{g1.id}",
            json={"customer_name": "Changed Guest"},
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert rename.status_code == 409

        # Safe contact update on walk-in guest succeeds
        safe_upd = client.put(
            f"/api/v1/customers/{g1.id}",
            json={"phone": "+91 80000 12345", "email": "desk@nexora.local"},
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        )
        assert safe_upd.status_code == 200
        assert safe_upd.json()["phone"] == "+91 80000 12345"
    finally:
        app.dependency_overrides.clear()


def test_filters_sorting_audit_actions_and_currency_spending_summary():
    SessionLocal = _sqlite_m03_session_factory()

    def _override_get_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    try:
        c1 = client.post(
            "/api/v1/customers",
            json={
                "customer_name": "Apex Retail",
                "uci_customer_ref": "UCI-9001",
                "phone": "+91 9876543210",
                "email": "apex@retail.in",
                "billing_address": "MG Road",
                "city": "Bengaluru",
                "postal_code": "560001",
                "country": "India",
            },
            headers={
                "X-NEXORA-Workspace": "Store Manager (Admin)",
                "X-Correlation-ID": "corr-m03-create",
            },
        )
        assert c1.status_code == 201
        c1_id = c1.json()["id"]

        c2 = client.post(
            "/api/v1/customers",
            json={
                "customer_name": "Britannia Goods",
                "uci_customer_ref": "UCI-9002",
                "phone": "+44 20 7946 0958",
                "email": "orders@britannia.co.uk",
                "billing_address": "10 Downing",
                "city": "London",
                "postal_code": "SW1A 2AA",
                "country": "United Kingdom",
            },
            headers={"X-NEXORA-Workspace": "Finance Staff"},
        )
        assert c2.status_code == 201

        # Search by phone, email, uci_customer_ref, and country filter
        by_phone = client.get("/api/v1/customers", params={"search": "9876543210"})
        assert by_phone.status_code == 200
        assert by_phone.json()["total"] == 1
        assert by_phone.json()["total_pages"] == 1
        assert by_phone.json()["items"][0]["customer_name"] == "Apex Retail"

        by_country = client.get("/api/v1/customers", params={"country": "United Kingdom"})
        assert by_country.status_code == 200
        assert by_country.json()["total"] == 1
        assert by_country.json()["items"][0]["customer_name"] == "Britannia Goods"

        # Invalid sort_by returns 422
        bad_sort = client.get("/api/v1/customers", params={"sort_by": "drop_table"})
        assert bad_sort.status_code == 422

        # Deactivate + reactivate emits CUSTOMER_DEACTIVATED / CUSTOMER_REACTIVATED with correlation_id
        deact = client.patch(
            f"/api/v1/customers/{c1_id}/status",
            json={"is_active": False},
            headers={
                "X-NEXORA-Workspace": "Store Manager (Admin)",
                "X-Correlation-ID": "corr-m03-deact",
            },
        )
        assert deact.status_code == 200
        assert deact.json()["is_active"] is False

        react = client.patch(
            f"/api/v1/customers/{c1_id}/status",
            json={"is_active": True},
            headers={
                "X-NEXORA-Workspace": "Store Manager (Admin)",
                "X-Correlation-ID": "corr-m03-react",
            },
        )
        assert react.status_code == 200
        assert react.json()["is_active"] is True

        with SessionLocal() as s:
            outbox_rows = s.execute(select(AuditOutbox).order_by(AuditOutbox.id.asc())).scalars().all()
            actions = [(row.payload.get("action"), row.correlation_id) for row in outbox_rows]
            assert ("CUSTOMER_CREATED", "corr-m03-create") in actions
            assert ("CUSTOMER_DEACTIVATED", "corr-m03-deact") in actions
            assert ("CUSTOMER_REACTIVATED", "corr-m03-react") in actions

        # Seed currency-separated transactions & invoices for c1_id
        with SessionLocal() as s, s.begin():
            s.add_all(
                [
                    Transaction(
                        invoice_number="TXN-INR-1",
                        customer_id=c1_id,
                        transaction_date=datetime(2026, 1, 10, 10, 0, 0),
                        country="India",
                        currency_code="INR",
                        total_amount=Decimal("1500.00"),
                        status="completed",
                        action_source="UI",
                    ),
                    Transaction(
                        invoice_number="TXN-GBP-1",
                        customer_id=c1_id,
                        transaction_date=datetime(2011, 5, 10, 10, 0, 0),
                        country="United Kingdom",
                        source_origin="uci_historical",
                        currency_code="GBP",
                        total_amount=Decimal("250.50"),
                        status="completed",
                        action_source="SYSTEM",
                    ),
                    Invoice(
                        invoice_number="INV-INR-1",
                        customer_id=c1_id,
                        billing_snapshot={"customer_name": "Apex Retail"},
                        currency_code="INR",
                        invoice_date=date(2026, 1, 10),
                        subtotal=Decimal("1500.00"),
                        tax_rate=Decimal("0.00"),
                        tax_amount=Decimal("0.00"),
                        grand_total=Decimal("1500.00"),
                        action_source="UI",
                    ),
                ]
            )

        detail = client.get(f"/api/v1/customers/{c1_id}")
        assert detail.status_code == 200
        summary = detail.json()["spending_summary"]
        assert len(summary) == 2
        by_curr = {row["currency_code"]: row for row in summary}
        assert Decimal(str(by_curr["INR"]["total_sales_amount"])) == Decimal("1500.00")
        assert Decimal(str(by_curr["INR"]["total_invoiced_amount"])) == Decimal("1500.00")
        assert Decimal(str(by_curr["GBP"]["total_sales_amount"])) == Decimal("250.50")
        assert Decimal(str(by_curr["GBP"]["total_invoiced_amount"])) == Decimal("0.00")
    finally:
        app.dependency_overrides.clear()
