"""Stage B1.1 unit, DDL compilation, Alembic 0002, idempotency, and M01 compatibility tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from app.models import (
    AuditLog,
    AuditOutbox,
    Base,
    Category,
    Customer,
    IdempotencyRecord,
    Inventory,
    OperationalSetting,
    Product,
    Supplier,
    SupplierProduct,
    UomConversion,
)
from app.schemas.category import CategoryCreate
from app.schemas.product import ProductCreate
from app.services.category_service import category_service
from app.services.contracts import AuditEventPayload
from app.services.idempotency import (
    IdempotencyConflictError,
    IdempotencyRetentionClass,
    IdempotencyValidationError,
    compute_request_hash,
    filter_allowlisted_headers,
    idempotency_service,
    is_expected_mysql_duplicate_key_error,
    validate_binary_key,
)
from app.services.product_service import product_service

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(db_url: str = "mysql+pymysql://u:p@localhost:3306/nexora_test") -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _sqlite_session_factory(*_tables) -> sessionmaker[Session]:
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
        conn.execute(
            text(
                """
                CREATE TABLE categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(100) NOT NULL UNIQUE,
                    description VARCHAR(255),
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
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
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE inventory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL UNIQUE,
                    current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                    reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                    minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000,
                    safety_factor NUMERIC(4, 2) NOT NULL DEFAULT 1.20,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    operator_ref VARCHAR(64),
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE audit_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                    correlation_id VARCHAR(64) NOT NULL,
                    payload JSON NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL DEFAULT 5,
                    next_retry_at DATETIME,
                    status VARCHAR(16) NOT NULL DEFAULT 'pending',
                    last_error TEXT,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE idempotency_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module VARCHAR(64) NOT NULL,
                    operation VARCHAR(64) NOT NULL,
                    scope_key BLOB NOT NULL,
                    idempotency_key BLOB NOT NULL,
                    request_hash CHAR(64) NOT NULL,
                    status VARCHAR(16) NOT NULL DEFAULT 'completed',
                    http_status INTEGER NOT NULL,
                    response_headers JSON,
                    response_body JSON,
                    result_ref VARCHAR(128),
                    response_purged BOOLEAN NOT NULL DEFAULT 0,
                    key_expires_at DATETIME,
                    response_expires_at DATETIME,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (module, operation, scope_key, idempotency_key)
                )
                """
            )
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class _FakeAuditService:
    def record_tier1_event(self, session: Session, event: AuditEventPayload):
        raise NotImplementedError

    def record_tier2_event(self, session: Session, event: AuditEventPayload) -> AuditOutbox:
        row = AuditOutbox(
            idempotency_key=event.idempotency_key or f"audit-{event.correlation_id}",
            correlation_id=event.correlation_id,
            payload={"module": event.module, "action": event.action, "entity_id": event.entity_id},
            status="pending",
        )
        session.add(row)
        session.flush()
        return row


class _FakeInventoryInitializer:
    def initialize_product_inventory(self, session: Session, *, product_id: int, **kwargs) -> Inventory:
        inv = Inventory(product_id=product_id)
        session.add(inv)
        session.flush()
        return inv


# ---------------------------------------------------------------------------
# 1. Migration 0002 & Schema Accounting
# ---------------------------------------------------------------------------


def test_alembic_0002_revision_chain_and_offline_sql():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    rev_0002 = script.get_revision("0002_shared_config_and_parties")
    assert rev_0002 is not None
    assert rev_0002.down_revision == "0001_stage1_foundation"

    buf_up = io.StringIO()
    cfg_up = _alembic_config()
    cfg_up.output_buffer = buf_up
    command.upgrade(cfg_up, "0001_stage1_foundation:0002_shared_config_and_parties", sql=True)
    up_sql = buf_up.getvalue()
    for tbl in (
        "operational_settings",
        "suppliers",
        "supplier_products",
        "customers",
        "idempotency_records",
    ):
        assert f"CREATE TABLE {tbl}" in up_sql
    assert "uq_idem_scope_key" in up_sql
    assert "VARBINARY(128)" in up_sql
    assert "fk_sp_supplier" in up_sql
    assert "fk_sp_product" in up_sql
    assert "audit_outbox" not in up_sql

    buf_down = io.StringIO()
    cfg_down = _alembic_config()
    cfg_down.output_buffer = buf_down
    command.downgrade(cfg_down, "0002_shared_config_and_parties:0001_stage1_foundation", sql=True)
    down_sql = buf_down.getvalue()
    # Reverse FK drop order
    idx_idem = down_sql.index("DROP TABLE idempotency_records")
    idx_cust = down_sql.index("DROP TABLE customers")
    idx_sp = down_sql.index("DROP TABLE supplier_products")
    idx_sup = down_sql.index("DROP TABLE suppliers")
    idx_ops = down_sql.index("DROP TABLE operational_settings")
    assert idx_idem < idx_cust < idx_sp < idx_sup < idx_ops


def test_metadata_table_fk_accounting_and_mysql_ddl():
    expected_tables = {
        "categories",
        "audit_logs",
        "audit_outbox",
        "products",
        "uom_conversions",
        "inventory",
        "operational_settings",
        "suppliers",
        "supplier_products",
        "customers",
        "idempotency_records",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))

    # Stage 1 audit_outbox must remain untouched (no version column)
    assert "version" not in AuditOutbox.__table__.columns

    # Exact FK accounting for 0001 + 0002
    fk_names = {
        fk.name
        for tbl_name in expected_tables
        for fk in Base.metadata.tables[tbl_name].foreign_keys
    }
    assert fk_names == {
        "fk_products_category",
        "fk_uom_product",
        "fk_inventory_product",
        "fk_sp_supplier",
        "fk_sp_product",
    }

    idem_ddl = str(CreateTable(IdempotencyRecord.__table__).compile(dialect=mysql.dialect()))
    assert "scope_key VARBINARY(128) NOT NULL" in idem_ddl
    assert "idempotency_key VARBINARY(128) NOT NULL" in idem_ddl
    assert "request_hash CHAR(64) NOT NULL" in idem_ddl
    assert "CONSTRAINT uq_idem_scope_key UNIQUE (module, operation, scope_key, idempotency_key)" in idem_ddl
    assert "chk_idem_nonempty_keys" in idem_ddl
    assert "chk_idem_purge_state" in idem_ddl

    sp_ddl = str(CreateTable(SupplierProduct.__table__).compile(dialect=mysql.dialect()))
    assert "GENERATED ALWAYS AS (IF(is_active = TRUE, supplier_id, NULL)) VIRTUAL" in sp_ddl
    assert "uq_sp_one_active_pair" in sp_ddl
    assert "uq_sp_one_active_preferred" in sp_ddl
    assert "uq_sp_id_sup_prod" in sp_ddl


# ---------------------------------------------------------------------------
# 2. Idempotency Key Validation & Duplicate Parser
# ---------------------------------------------------------------------------


def test_binary_key_validation_preserves_bytes_and_enforces_limits():
    # Exact preservation (no trim, no case-fold)
    assert validate_binary_key(" AbC-123 ", field_name="idempotency_key") == b" AbC-123 "
    assert validate_binary_key("KeyCase", field_name="scope_key") == b"KeyCase"

    # Empty & whitespace-only rejected
    for bad in ("", " ", "\t\n  "):
        with pytest.raises(IdempotencyValidationError):
            validate_binary_key(bad, field_name="idempotency_key")

    # 128 UTF-8 bytes allowed; 129 UTF-8 bytes rejected (including multi-byte)
    exact_128 = "a" * 128
    assert len(validate_binary_key(exact_128, field_name="idempotency_key")) == 128
    with pytest.raises(IdempotencyValidationError):
        validate_binary_key("a" * 129, field_name="idempotency_key")

    # 64 x 2-byte char = 128 bytes ok; 65 x 2-byte = 130 bytes rejected
    utf8_128 = "\u00e9" * 64
    assert len(validate_binary_key(utf8_128, field_name="scope_key")) == 128
    with pytest.raises(IdempotencyValidationError):
        validate_binary_key("\u00e9" * 65, field_name="scope_key")


def test_mysql_1062_duplicate_key_parser_positive_and_negative_cases():
    def _make_integrity(args):
        orig = MagicMock()
        orig.args = args
        return IntegrityError("INSERT ...", {}, orig)

    # Positive: qualified and unqualified
    assert is_expected_mysql_duplicate_key_error(
        _make_integrity((1062, "Duplicate entry 'k1' for key 'idempotency_records.uq_idem_scope_key'")),
        expected_table="idempotency_records",
        expected_constraint="uq_idem_scope_key",
    )
    assert is_expected_mysql_duplicate_key_error(
        _make_integrity((1062, "Duplicate entry 'k1' for key 'uq_idem_scope_key'")),
        expected_table="idempotency_records",
        expected_constraint="uq_idem_scope_key",
    )

    # Negative: wrong key, wrong table, non-1062, malformed
    negatives = [
        (1062, "Duplicate entry '1' for key 'idempotency_records.PRIMARY'"),
        (1062, "Duplicate entry 'k1' for key 'orders.uq_idem_scope_key'"),
        (1452, "Cannot add or update a child row: a foreign key constraint fails"),
        (3819, "Check constraint 'chk_idem_nonempty_keys' is violated."),
        (1062, "Duplicate entry 'k1'"),
        (),
    ]
    for args in negatives:
        assert not is_expected_mysql_duplicate_key_error(
            _make_integrity(args),
            expected_table="idempotency_records",
            expected_constraint="uq_idem_scope_key",
        )


def test_fingerprint_and_header_allowlist():
    h1 = compute_request_hash({"b": 2, "a": 1})
    h2 = compute_request_hash({"a": 1, "b": 2})
    h3 = compute_request_hash({"a": 1, "b": 3})
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3

    filtered = filter_allowlisted_headers(
        {"Content-Type": "application/json", "Authorization": "Bearer secret", "X-Correlation-ID": "c1"}
    )
    assert filtered == {"content-type": "application/json", "x-correlation-id": "c1"}


# ---------------------------------------------------------------------------
# 3. Idempotency Lifecycle, Tombstones, Cleanup & Caller Transaction Ownership
# ---------------------------------------------------------------------------


def test_idempotency_replay_conflict_expiration_and_cleanup():
    SessionLocal = _sqlite_session_factory(IdempotencyRecord.__table__)
    req_hash = compute_request_hash({"sku": "A1", "qty": 5})
    other_hash = compute_request_hash({"sku": "A1", "qty": 9})
    t0 = datetime(2026, 11, 30, 10, 0, 0)

    # 1. First operational request commits inside caller transaction
    with SessionLocal() as s, s.begin():
        outcome = idempotency_service.record_completed(
            s,
            module="M01",
            operation="create_product",
            scope_key="org:1",
            idempotency_key="OpKey-1",
            request_hash=req_hash,
            http_status=201,
            response_headers={"Content-Type": "application/json", "X-Secret": "drop"},
            response_body={"id": 10},
            result_ref="product:10",
            retention_class=IdempotencyRetentionClass.OPERATIONAL,
            now=t0,
        )
        assert not outcome.is_replay
        assert outcome.record is not None

    # 2. Replay before expiry returns cached response; case-sensitive key check
    with SessionLocal() as s, s.begin():
        replay = idempotency_service.lookup_for_replay(
            s,
            module="M01",
            operation="create_product",
            scope_key="org:1",
            idempotency_key="OpKey-1",
            request_hash=req_hash,
            now=t0 + timedelta(days=1),
        )
        assert replay is not None
        assert replay.http_status == 201
        assert replay.response_body == {"id": 10}
        assert replay.response_headers == {"content-type": "application/json"}

        # Different case is a distinct binary key
        assert (
            idempotency_service.lookup_for_replay(
                s,
                module="M01",
                operation="create_product",
                scope_key="org:1",
                idempotency_key="opkey-1",
                request_hash=req_hash,
                now=t0 + timedelta(days=1),
            )
            is None
        )

    # 3. Fingerprint mismatch -> HTTP 409
    with SessionLocal() as s, s.begin():
        with pytest.raises(IdempotencyConflictError, match="different request payload"):
            idempotency_service.lookup_for_replay(
                s,
                module="M01",
                operation="create_product",
                scope_key="org:1",
                idempotency_key="OpKey-1",
                request_hash=other_hash,
                now=t0 + timedelta(days=1),
            )

    # 4. Expired operational key before cleanup -> HTTP 409
    t_expired = t0 + timedelta(days=31)
    with SessionLocal() as s, s.begin():
        with pytest.raises(IdempotencyConflictError, match="expired"):
            idempotency_service.lookup_for_replay(
                s,
                module="M01",
                operation="create_product",
                scope_key="org:1",
                idempotency_key="OpKey-1",
                request_hash=req_hash,
                now=t_expired,
            )

    # 5. Cleanup deletes expired operational row -> key reuse permitted
    with SessionLocal() as s, s.begin():
        deleted = idempotency_service.cleanup_expired_operational_records(s, now=t_expired)
        assert deleted == 1

    with SessionLocal() as s, s.begin():
        assert (
            idempotency_service.lookup_for_replay(
                s,
                module="M01",
                operation="create_product",
                scope_key="org:1",
                idempotency_key="OpKey-1",
                request_hash=other_hash,
                now=t_expired,
            )
            is None
        )


def test_financial_tombstone_purge_clears_result_ref_and_keeps_permanent_409():
    SessionLocal = _sqlite_session_factory(IdempotencyRecord.__table__)
    req_hash = compute_request_hash({"invoice_id": 99, "amount": "1500.00"})
    t0 = datetime(2026, 1, 1, 0, 0, 0)

    with SessionLocal() as s, s.begin():
        outcome = idempotency_service.record_completed(
            s,
            module="M17",
            operation="create_invoice",
            scope_key="order:50",
            idempotency_key="FinKey-1",
            request_hash=req_hash,
            http_status=201,
            response_headers={"Content-Type": "application/json"},
            response_body={"invoice_id": 99},
            result_ref="invoice:99",
            retention_class=IdempotencyRetentionClass.FINANCIAL,
            financial_grace_days=30,
            now=t0,
        )
        assert outcome.record.key_expires_at is None
        assert outcome.record.response_expires_at == t0 + timedelta(days=395)

    # Purge after 365 + 30 days
    t_purge = t0 + timedelta(days=396)
    with SessionLocal() as s, s.begin():
        purged = idempotency_service.purge_expired_financial_responses(s, now=t_purge)
        assert purged == 1
        # Cleanup of operational keys must NEVER delete financial tombstones
        assert idempotency_service.cleanup_expired_operational_records(s, now=t_purge) == 0

    with SessionLocal() as s, s.begin():
        row = s.execute(select(IdempotencyRecord)).scalar_one()
        assert row.response_purged is True
        assert row.response_headers is None
        assert row.response_body is None
        assert row.result_ref is None
        assert row.key_expires_at is None

        with pytest.raises(IdempotencyConflictError, match="purged"):
            idempotency_service.lookup_for_replay(
                s,
                module="M17",
                operation="create_invoice",
                scope_key="order:50",
                idempotency_key="FinKey-1",
                request_hash=req_hash,
                now=t_purge,
            )


def test_savepoint_1062_collision_returns_replay_via_locking_read(monkeypatch):
    SessionLocal = _sqlite_session_factory(IdempotencyRecord.__table__)
    req_hash = compute_request_hash({"op": "test"})
    t0 = datetime(2026, 11, 30, 12, 0, 0)

    # Pre-seed winning row from concurrent transaction
    with SessionLocal() as s, s.begin():
        idempotency_service.record_completed(
            s,
            module="M01",
            operation="create_category",
            scope_key="global",
            idempotency_key="dup-1",
            request_hash=req_hash,
            http_status=201,
            response_body={"id": 7},
            now=t0,
        )

    # Simulate SQLAlchemy raising MySQL 1062 on uq_idem_scope_key inside begin_nested()
    with SessionLocal() as s, s.begin():
        orig_flush = s.flush
        call_count = {"n": 0}

        def _fake_flush(*args, **kwargs):
            call_count["n"] += 1
            # 1st flush is pre-savepoint business flush; 2nd flush is inside begin_nested()
            if call_count["n"] == 2:
                orig = MagicMock()
                orig.args = (1062, "Duplicate entry 'dup-1' for key 'idempotency_records.uq_idem_scope_key'")
                raise IntegrityError("INSERT INTO idempotency_records ...", {}, orig)
            return orig_flush(*args, **kwargs)

        monkeypatch.setattr(s, "flush", _fake_flush)
        outcome = idempotency_service.record_completed(
            s,
            module="M01",
            operation="create_category",
            scope_key="global",
            idempotency_key="dup-1",
            request_hash=req_hash,
            http_status=201,
            response_body={"id": 999},
            now=t0,
        )
        assert outcome.is_replay
        assert outcome.replay.response_body == {"id": 7}


# ---------------------------------------------------------------------------
# 4. M01 Backward Compatibility & Caller-Owned Outer Transaction
# ---------------------------------------------------------------------------


def test_m01_standalone_commit_true_and_composable_commit_false():
    SessionLocal = _sqlite_session_factory(
        Category.__table__,
        Product.__table__,
        Inventory.__table__,
        AuditOutbox.__table__,
        IdempotencyRecord.__table__,
    )
    audit = _FakeAuditService()
    inv_init = _FakeInventoryInitializer()

    # 1. Standalone commit=True preserved
    with SessionLocal() as s:
        cat = category_service.create_category(
            s,
            CategoryCreate(name="StandaloneCat", description="ok"),
            audit_service=audit,
            commit=True,
        )
        assert cat.id is not None

    with SessionLocal() as s:
        assert s.execute(select(Category).where(Category.name == "StandaloneCat")).scalar_one()

    # 2. Composable commit=False inside caller-owned transaction: rollback rolls back ALL
    with SessionLocal() as s:
        try:
            with s.begin():
                cat2 = category_service.create_category(
                    s,
                    CategoryCreate(name="RolledBackCat"),
                    audit_service=audit,
                    commit=False,
                )
                idempotency_service.record_completed(
                    s,
                    module="M01",
                    operation="create_category",
                    scope_key="global",
                    idempotency_key="rb-key-1",
                    request_hash=compute_request_hash({"name": "RolledBackCat"}),
                    http_status=201,
                    response_body={"id": cat2.id},
                )
                raise RuntimeError("Simulated outer failure after M01 + idempotency")
        except RuntimeError:
            pass

    with SessionLocal() as s:
        assert s.execute(select(Category).where(Category.name == "RolledBackCat")).scalar_one_or_none() is None
        assert s.execute(select(IdempotencyRecord)).scalar_one_or_none() is None

    # 3. Composable commit=False commits atomically when caller commits
    with SessionLocal() as s, s.begin():
        prod = product_service.create_product(
            s,
            ProductCreate(
                stock_code="B1-SKU-01",
                description="Composable Product",
                current_unit_price=Decimal("25.00"),
            ),
            audit_service=audit,
            inventory_initializer=inv_init,
            commit=False,
        )
        outcome = idempotency_service.record_completed(
            s,
            module="M01",
            operation="create_product",
            scope_key="global",
            idempotency_key="commit-key-1",
            request_hash=compute_request_hash({"stock_code": "B1-SKU-01"}),
            http_status=201,
            response_body={"id": prod.id},
        )
        assert not outcome.is_replay

    with SessionLocal() as s:
        assert s.execute(select(Product).where(Product.stock_code == "B1-SKU-01")).scalar_one()
        assert s.execute(select(IdempotencyRecord)).scalar_one()
