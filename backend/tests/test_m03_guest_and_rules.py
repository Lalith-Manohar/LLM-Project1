"""M03 Customer Management extended tests: guest customer, filters, sorting, audit, spending."""

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditOutbox
from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice
from app.models.transaction import Transaction
from app.schemas.customer import CustomerCreate
from app.services.customer_service import (
    WALK_IN_GUEST_REF,
    CustomerConflictError,
    create_customer,
    ensure_guest_customer_initialized,
)
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users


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
            """CREATE TABLE credit_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, credit_note_number VARCHAR(64) NOT NULL UNIQUE, idempotency_key VARCHAR(128), invoice_id INTEGER NOT NULL, return_id INTEGER, currency_code CHAR(3) NOT NULL DEFAULT 'INR', amount NUMERIC(12, 2) NOT NULL, reason TEXT NOT NULL, selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL DEFAULT 'UI', operator_ref VARCHAR(64), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, module VARCHAR(64) NOT NULL, action VARCHAR(64) NOT NULL, entity_type VARCHAR(64) NOT NULL, entity_id VARCHAR(64) NOT NULL, outcome VARCHAR(16) NOT NULL, audit_tier VARCHAR(24) NOT NULL, idempotency_key VARCHAR(128), selected_workspace VARCHAR(32), action_source VARCHAR(16) NOT NULL, operator_ref VARCHAR(64), correlation_id VARCHAR(64), before_values JSON, after_values JSON, error_summary VARCHAR(500), timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE audit_outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, idempotency_key VARCHAR(128) NOT NULL UNIQUE, correlation_id VARCHAR(64), payload JSON NOT NULL, retry_count INTEGER NOT NULL DEFAULT 0, max_retries INTEGER NOT NULL DEFAULT 5, next_retry_at DATETIME, status VARCHAR(16) NOT NULL DEFAULT 'pending', last_error VARCHAR(500), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        ):
            conn.execute(text(ddl))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    ensure_demo_users(factory)
    return factory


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
    client = LegacyAuthorizedTestClient(app)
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
    client = LegacyAuthorizedTestClient(app)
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

        # Seed currency-separated transactions, invoices, and credit notes for c1_id
        with SessionLocal() as s, s.begin():
            inv = Invoice(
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
            )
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
                    inv,
                ]
            )
            s.flush()
            s.add(
                CreditNote(
                    credit_note_number="CN-INR-1",
                    invoice_id=inv.id,
                    currency_code="INR",
                    amount=Decimal("300.00"),
                    reason="Partial return credit",
                    action_source="UI",
                )
            )

        detail = client.get(f"/api/v1/customers/{c1_id}")
        assert detail.status_code == 200
        summary = detail.json()["spending_summary"]
        assert len(summary) == 2
        by_curr = {row["currency_code"]: row for row in summary}
        assert Decimal(str(by_curr["INR"]["total_sales_amount"])) == Decimal("1500.00")
        assert Decimal(str(by_curr["INR"]["total_invoiced_amount"])) == Decimal("1500.00")
        assert Decimal(str(by_curr["INR"]["total_credited_amount"])) == Decimal("300.00")
        assert Decimal(str(by_curr["INR"]["net_invoiced_amount"])) == Decimal("1200.00")
        assert Decimal(str(by_curr["GBP"]["total_sales_amount"])) == Decimal("250.50")
        assert Decimal(str(by_curr["GBP"]["total_invoiced_amount"])) == Decimal("0.00")
        assert Decimal(str(by_curr["GBP"]["net_invoiced_amount"])) == Decimal("0.00")

        # Customer with empty financial history returns []
        c2_id = c2.json()["id"]
        c2_detail = client.get(f"/api/v1/customers/{c2_id}")
        assert c2_detail.status_code == 200
        assert c2_detail.json()["spending_summary"] == []
    finally:
        app.dependency_overrides.clear()


def test_mysql_advisory_lock_timeout_failure_and_cleanup(caplog):
    def _make_mysql_session(lock_return, release_return=1):
        events: list[str] = []
        sess = MagicMock(spec=Session)
        bind = MagicMock()
        bind.dialect.name = "mysql"
        sess.bind = bind
        sess.get_bind.return_value = bind
        lock_conn = MagicMock()

        def _conn_execute(stmt):
            sql = str(stmt)
            res = MagicMock()
            if "GET_LOCK" in sql:
                events.append("GET_LOCK")
                res.scalar.return_value = lock_return
            elif "RELEASE_LOCK" in sql:
                events.append("RELEASE_LOCK")
                res.scalar.return_value = release_return
            return res

        def _sess_execute(_stmt):
            events.append("LOOKUP")
            return MagicMock()

        def _commit():
            events.append("COMMIT")

        def _rollback():
            events.append("ROLLBACK")

        lock_conn.execute.side_effect = _conn_execute
        sess.execute.side_effect = _sess_execute
        sess.commit.side_effect = _commit
        sess.rollback.side_effect = _rollback
        bind.connect.return_value = lock_conn
        sess.in_transaction.return_value = False
        return sess, lock_conn, events

    # Active caller transaction on MySQL is rejected rather than silently committed
    sess_in_tx, conn_tx, _ = _make_mysql_session(1)
    sess_in_tx.in_transaction.return_value = True
    with pytest.raises(RuntimeError, match="no active caller transaction"):
        ensure_guest_customer_initialized(sess_in_tx)
    conn_tx.execute.assert_not_called()

    # GET_LOCK returns 0 (timeout) -> raises CustomerConflictError, closes lock_conn
    sess0, conn0, _ = _make_mysql_session(0)
    with pytest.raises(CustomerConflictError, match="Timed out"):
        ensure_guest_customer_initialized(sess0)
    sess0.execute.assert_not_called()
    conn0.close.assert_called_once()

    # GET_LOCK returns None (failure) -> raises RuntimeError, closes lock_conn
    sess_none, conn_none, _ = _make_mysql_session(None)
    with pytest.raises(RuntimeError, match="Failed to acquire"):
        ensure_guest_customer_initialized(sess_none)
    sess_none.execute.assert_not_called()
    conn_none.close.assert_called_once()

    # GET_LOCK returns 1 -> GET_LOCK -> LOOKUP -> COMMIT -> RELEASE_LOCK on same lock_conn
    sess_ok, conn_ok, events_ok = _make_mysql_session(1, release_return=1)
    existing_guest = Customer(id=1, uci_customer_ref=WALK_IN_GUEST_REF, customer_name="Walk-In Guest")
    sess_ok.execute.side_effect = None

    def _ok_lookup(_stmt):
        events_ok.append("LOOKUP")
        res = MagicMock()
        res.scalars.return_value.first.return_value = existing_guest
        return res

    sess_ok.execute.side_effect = _ok_lookup
    res = ensure_guest_customer_initialized(sess_ok)
    assert res is existing_guest
    assert events_ok == ["GET_LOCK", "LOOKUP", "COMMIT", "RELEASE_LOCK"]
    sess_ok.connection.assert_not_called()
    conn_ok.invalidate.assert_not_called()
    conn_ok.close.assert_called_once()

    # Exception during lookup/insert -> GET_LOCK -> ROLLBACK -> RELEASE_LOCK on same lock_conn
    sess_err, conn_err, events_err = _make_mysql_session(1, release_return=1)

    def _fail_lookup(_stmt):
        events_err.append("LOOKUP")
        raise RuntimeError("DB failure during seed")

    sess_err.execute.side_effect = _fail_lookup
    with pytest.raises(RuntimeError, match="DB failure during seed"):
        ensure_guest_customer_initialized(sess_err)
    assert events_err == ["GET_LOCK", "LOOKUP", "ROLLBACK", "RELEASE_LOCK"]
    sess_err.connection.assert_not_called()
    conn_err.invalidate.assert_not_called()
    conn_err.close.assert_called_once()

    # RELEASE_LOCK failure (exception) -> logs error, invalidates lock_conn, closes lock_conn
    sess_rel_err, conn_rel_err, _ = _make_mysql_session(1)

    def _fail_release(stmt):
        sql = str(stmt)
        if "RELEASE_LOCK" in sql:
            raise RuntimeError("Lost MySQL connection on release")
        res = MagicMock()
        res.scalar.return_value = 1
        return res

    conn_rel_err.execute.side_effect = _fail_release
    sess_rel_err.execute.side_effect = None
    sess_rel_err.execute.return_value.scalars.return_value.first.return_value = existing_guest
    caplog.clear()
    ensure_guest_customer_initialized(sess_rel_err)
    assert "Failed to release Walk-In Guest advisory lock" in caplog.text
    conn_rel_err.invalidate.assert_called_once()
    conn_rel_err.close.assert_called_once()

    # Connection-bound Session on MySQL is rejected clearly
    from sqlalchemy.engine import Connection

    sess_conn_bind = MagicMock(spec=Session)
    conn_bind = MagicMock()
    conn_bind.__class__ = Connection
    conn_bind.dialect = MagicMock()
    conn_bind.dialect.name = "mysql"
    sess_conn_bind.bind = conn_bind
    sess_conn_bind.get_bind.return_value = conn_bind
    with pytest.raises(RuntimeError, match="Engine-bound Session"):
        ensure_guest_customer_initialized(sess_conn_bind)

    # Cleanup failure (RELEASE_LOCK + close raising) does not mask original transaction exception
    sess_mask, conn_mask, _ = _make_mysql_session(1)
    sess_mask.execute.side_effect = ValueError("Original insert error")
    conn_mask.close.side_effect = RuntimeError("Secondary close error")
    caplog.clear()
    with pytest.raises(ValueError, match="Original insert error"):
        ensure_guest_customer_initialized(sess_mask)
    assert "Failed to close MySQL advisory-lock connection" in caplog.text


def test_guest_init_session_none_commits_via_session_scope(monkeypatch):
    from contextlib import contextmanager
    import app.services.customer_service as cs

    events: list[str] = []
    SessionLocal = _sqlite_m03_session_factory()

    fake_engine = MagicMock()
    fake_engine.dialect.name = "mysql"
    lock_conn = MagicMock()

    def _conn_exec(stmt):
        sql = str(stmt)
        res = MagicMock()
        if "GET_LOCK" in sql:
            events.append("GET_LOCK")
            res.scalar.return_value = 1
        elif "RELEASE_LOCK" in sql:
            events.append("RELEASE_LOCK")
            res.scalar.return_value = 1
        return res

    lock_conn.execute.side_effect = _conn_exec
    fake_engine.connect.return_value = lock_conn

    @contextmanager
    def _test_session_scope():
        with SessionLocal() as s:
            try:
                yield s
                s.commit()
                events.append("COMMIT")
            except Exception:
                s.rollback()
                events.append("ROLLBACK")
                raise

    monkeypatch.setattr(cs, "get_engine", lambda: fake_engine)
    monkeypatch.setattr(cs, "session_scope", _test_session_scope)

    guest = ensure_guest_customer_initialized()
    assert guest.uci_customer_ref == WALK_IN_GUEST_REF
    assert events == ["GET_LOCK", "COMMIT", "RELEASE_LOCK"]
    lock_conn.close.assert_called_once()


def test_over_credit_preserves_negative_net_invoiced_amount_and_multiple_credit_notes():
    from app.services.customer_service import get_customer_spending_summary

    SessionLocal = _sqlite_m03_session_factory()
    with SessionLocal() as s, s.begin():
        cust = create_customer(
            s,
            CustomerCreate(
                customer_name="OverCredit Buyer",
                billing_address="22 Market St",
                city="Mumbai",
                postal_code="400001",
                country="India",
            ),
            workspace="Finance Staff",
        )
        inv_inr = Invoice(
            invoice_number="INV-OC-1",
            customer_id=cust.id,
            billing_snapshot={"customer_name": "OverCredit Buyer"},
            currency_code="INR",
            invoice_date=date(2026, 2, 1),
            subtotal=Decimal("500.00"),
            tax_rate=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            grand_total=Decimal("500.00"),
            action_source="UI",
        )
        inv_gbp = Invoice(
            invoice_number="INV-OC-2",
            customer_id=cust.id,
            billing_snapshot={"customer_name": "OverCredit Buyer"},
            currency_code="GBP",
            invoice_date=date(2026, 2, 1),
            subtotal=Decimal("100.00"),
            tax_rate=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            grand_total=Decimal("100.00"),
            action_source="UI",
        )
        s.add_all([inv_inr, inv_gbp])
        s.flush()
        s.add_all(
            [
                CreditNote(
                    credit_note_number="CN-OC-1",
                    invoice_id=inv_inr.id,
                    currency_code="INR",
                    amount=Decimal("400.00"),
                    reason="Credit 1",
                    action_source="UI",
                ),
                CreditNote(
                    credit_note_number="CN-OC-2",
                    invoice_id=inv_inr.id,
                    currency_code="INR",
                    amount=Decimal("300.00"),
                    reason="Credit 2",
                    action_source="UI",
                ),
            ]
        )

    with SessionLocal() as s:
        summary = get_customer_spending_summary(s, cust.id)
        by_curr = {row.currency_code: row for row in summary}
        assert by_curr["INR"].total_invoiced_amount == Decimal("500.00")
        assert by_curr["INR"].total_credited_amount == Decimal("700.00")
        assert by_curr["INR"].net_invoiced_amount == Decimal("-200.00")
        assert by_curr["GBP"].total_invoiced_amount == Decimal("100.00")
        assert by_curr["GBP"].total_credited_amount == Decimal("0.00")
        assert by_curr["GBP"].net_invoiced_amount == Decimal("100.00")


def test_audit_outbox_rolls_back_with_customer_mutation():
    SessionLocal = _sqlite_m03_session_factory()
    payload = CustomerCreate(
        customer_name="Rollback Co",
        billing_address="1 Test Way",
        city="Pune",
        postal_code="411001",
        country="India",
    )
    with pytest.raises(RuntimeError, match="Simulated failure"):
        with SessionLocal() as s, s.begin():
            create_customer(s, payload, workspace="Store Manager (Admin)", correlation_id="corr-rb")
            raise RuntimeError("Simulated failure")

    with SessionLocal() as s:
        assert s.execute(select(Customer)).scalars().all() == []
        assert s.execute(select(AuditOutbox)).scalars().all() == []


def test_m03_mutations_preserve_spending_summary_and_clear_optional_fields():
    SessionLocal = _sqlite_m03_session_factory()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = LegacyAuthorizedTestClient(app)
    try:
        res = client.post(
            "/api/v1/customers",
            json={
                "customer_name": "Summary Corp",
                "uci_customer_ref": "UCI-SUM-1",
                "email": "sum@example.com",
                "phone": "9998887776",
                "billing_address": "10 Main St",
                "shipping_address": "20 Warehouse Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "country": "India",
            },
            headers={"X-NEXORA-Workspace": "store_manager"},
        )
        assert res.status_code == 201
        cid = res.json()["id"]

        with SessionLocal() as s, s.begin():
            s.add(
                Invoice(
                    invoice_number="INV-SUM-1",
                    customer_id=cid,
                    billing_snapshot={"customer_name": "Summary Corp"},
                    currency_code="INR",
                    invoice_date=date(2026, 2, 1),
                    subtotal=Decimal("250.00"),
                    tax_rate=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    grand_total=Decimal("250.00"),
                    action_source="UI",
                )
            )

        upd = client.put(
            f"/api/v1/customers/{cid}",
            json={
                "email": None,
                "phone": None,
                "shipping_address": None,
                "state": None,
                "uci_customer_ref": None,
            },
            headers={"X-NEXORA-Workspace": "finance_staff"},
        )
        assert upd.status_code == 200
        ubody = upd.json()
        assert ubody["email"] is None
        assert ubody["phone"] is None
        assert ubody["shipping_address"] is None
        assert ubody["state"] is None
        assert ubody["uci_customer_ref"] is None
        assert ubody["billing_address"] == "10 Main St"
        assert ubody["city"] == "Bengaluru"
        assert len(ubody["spending_summary"]) == 1
        assert Decimal(str(ubody["spending_summary"][0]["total_invoiced_amount"])) == Decimal("250.00")

        st = client.patch(
            f"/api/v1/customers/{cid}/status",
            json={"is_active": False},
            headers={"X-NEXORA-Workspace": "store_manager"},
        )
        assert st.status_code == 200
        sbody = st.json()
        assert sbody["is_active"] is False
        assert len(sbody["spending_summary"]) == 1
        assert Decimal(str(sbody["spending_summary"][0]["total_invoiced_amount"])) == Decimal("250.00")
    finally:
        app.dependency_overrides.clear()
