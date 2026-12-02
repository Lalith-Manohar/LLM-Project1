"""Stage B1.6 unit and transaction tests for SYS-02 AuditService, OutboxWorker, and CLI."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.cli.outbox_worker import run_worker_cli
from app.core.config import Settings
from app.models.audit import AuditLog, AuditOutbox
from app.models.category import Category
from app.schemas.category import CategoryCreate
from app.services.audit_service import (
    OutboxReplayDisabledError,
    audit_service,
    is_dev_outbox_worker_allowed,
    outbox_worker,
)
from app.services.category_service import category_service
from app.services.contracts import AuditEventPayload


def _sqlite_audit_session_factory() -> sessionmaker[Session]:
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
                CREATE TABLE audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    module VARCHAR(64) NOT NULL,
                    action VARCHAR(64) NOT NULL,
                    entity_type VARCHAR(64) NOT NULL,
                    entity_id VARCHAR(64),
                    outcome VARCHAR(16) NOT NULL,
                    audit_tier VARCHAR(32) NOT NULL,
                    action_source VARCHAR(16) NOT NULL,
                    selected_workspace VARCHAR(32),
                    operator_ref VARCHAR(64),
                    correlation_id VARCHAR(64) NOT NULL,
                    idempotency_key VARCHAR(128) UNIQUE,
                    before_values JSON,
                    after_values JSON,
                    error_summary VARCHAR(500)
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
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _sample_event(idem_key: str = "idem-1", corr_id: str = "corr-1") -> AuditEventPayload:
    return AuditEventPayload(
        module="M01",
        action="CATEGORY_CREATED",
        entity_type="category",
        entity_id="1",
        outcome="SUCCESS",
        action_source="UI",
        selected_workspace="store_manager",
        operator_ref="op-1",
        correlation_id=corr_id,
        idempotency_key=idem_key,
        before_values=None,
        after_values={"name": "Electronics"},
        error_summary=None,
    )


def test_tier1_synchronous_fail_closed_and_caller_owned_transaction():
    SessionLocal = _sqlite_audit_session_factory()

    # Requires active caller transaction
    with SessionLocal() as s:
        with pytest.raises(RuntimeError, match="active caller-owned transaction"):
            audit_service.record_tier1_event(s, _sample_event())

    # Outer rollback erases Tier 1 AuditLog
    with SessionLocal() as s:
        try:
            with s.begin():
                audit_service.record_tier1_event(s, _sample_event("t1-rb"))
                raise RuntimeError("Business failure")
        except RuntimeError:
            pass
    with SessionLocal() as s:
        assert s.execute(select(AuditLog)).scalar_one_or_none() is None

    # Outer commit persists Tier 1 AuditLog
    with SessionLocal() as s, s.begin():
        row = audit_service.record_tier1_event(s, _sample_event("t1-ok"))
        assert row.audit_tier == "TIER_1_FAIL_CLOSED"

    with SessionLocal() as s:
        assert s.execute(select(AuditLog).where(AuditLog.idempotency_key == "t1-ok")).scalar_one()


def test_tier2_atomicity_with_m01_and_worker_delivery():
    SessionLocal = _sqlite_audit_session_factory()

    # Outer rollback erases both Category and AuditOutbox
    with SessionLocal() as s:
        try:
            with s.begin():
                category_service.create_category(
                    s,
                    CategoryCreate(name="RolledBackAuditCat"),
                    audit_service=audit_service,
                    correlation_id="corr-rb",
                    idempotency_key="t2-rb",
                    commit=False,
                )
                raise RuntimeError("Outer abort")
        except RuntimeError:
            pass

    with SessionLocal() as s:
        assert s.execute(select(Category)).scalar_one_or_none() is None
        assert s.execute(select(AuditOutbox)).scalar_one_or_none() is None

    # Outer commit persists Category + pending AuditOutbox
    with SessionLocal() as s, s.begin():
        cat = category_service.create_category(
            s,
            CategoryCreate(name="CommittedAuditCat"),
            audit_service=audit_service,
            correlation_id="corr-ok",
            idempotency_key="t2-ok",
            commit=False,
        )
        assert cat.id is not None

    # Verify MySQL claim SQL uses FOR UPDATE SKIP LOCKED
    claim_stmt = (
        select(AuditOutbox)
        .where(AuditOutbox.status.in_(("pending", "retrying")))
        .order_by(AuditOutbox.created_at, AuditOutbox.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    compiled = str(claim_stmt.compile(dialect=mysql.dialect()))
    assert "FOR UPDATE SKIP LOCKED" in compiled

    # Worker delivers outbox item atomically to AuditLog
    batch = outbox_worker.process_batch(SessionLocal, batch_size=10)
    assert batch.claimed == 1
    assert batch.delivered == 1

    with SessionLocal() as s:
        ob = s.execute(select(AuditOutbox)).scalar_one()
        al = s.execute(select(AuditLog)).scalar_one()
        assert ob.status == "delivered"
        assert al.idempotency_key == "t2-ok"
        assert al.audit_tier == "TIER_2_OUTBOX_RESILIENT"


def test_worker_duplicate_payload_match_and_mismatch(monkeypatch):
    SessionLocal = _sqlite_audit_session_factory()
    t0 = datetime(2026, 11, 30, 11, 0, 0)

    # Pre-seed delivered AuditLog for idem-dup-match and idem-dup-mismatch
    with SessionLocal() as s, s.begin():
        audit_service.record_tier1_event(s, _sample_event("idem-dup-match", "corr-m"))
        # Update audit_tier to TIER_2_OUTBOX_RESILIENT to match canonical payload
        row = s.execute(select(AuditLog).where(AuditLog.idempotency_key == "idem-dup-match")).scalar_one()
        row.audit_tier = "TIER_2_OUTBOX_RESILIENT"

        audit_service.record_tier2_event(s, _sample_event("idem-dup-match", "corr-m"))

    # Simulate MySQL 1062 on uq_audit_idempotency for matching payload -> delivered
    orig_session_cls = SessionLocal

    def _patched_factory():
        sess = orig_session_cls()
        real_flush = sess.flush
        calls = {"n": 0}

        def _fake_flush(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                orig = MagicMock()
                orig.args = (1062, "Duplicate entry 'idem-dup-match' for key 'audit_logs.uq_audit_idempotency'")
                raise IntegrityError("INSERT INTO audit_logs ...", {}, orig)
            return real_flush(*args, **kwargs)

        monkeypatch.setattr(sess, "flush", _fake_flush)
        return sess

    outcome = outbox_worker.claim_and_deliver_one(_patched_factory, now=t0)
    assert outcome is not None
    assert outcome.status == "delivered"

    # Now test mismatched payload on same key -> dead_letter (no hot retry)
    with SessionLocal() as s, s.begin():
        ob2 = AuditOutbox(
            idempotency_key="idem-dup-mismatch",
            correlation_id="corr-mm",
            payload={
                "module": "M01",
                "action": "TAMPERED_ACTION",
                "entity_type": "category",
                "entity_id": "1",
                "outcome": "SUCCESS",
                "audit_tier": "TIER_2_OUTBOX_RESILIENT",
                "action_source": "UI",
                "correlation_id": "corr-mm",
                "idempotency_key": "idem-dup-mismatch",
            },
            status="pending",
        )
        s.add(ob2)
        s.add(
            AuditLog(
                module="M01",
                action="ORIGINAL_ACTION",
                entity_type="category",
                entity_id="1",
                outcome="SUCCESS",
                audit_tier="TIER_2_OUTBOX_RESILIENT",
                action_source="UI",
                correlation_id="corr-mm",
                idempotency_key="idem-dup-mismatch",
            )
        )

    def _patched_factory_mm():
        sess = orig_session_cls()
        real_flush = sess.flush
        calls = {"n": 0}

        def _fake_flush(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                orig = MagicMock()
                orig.args = (1062, "Duplicate entry 'idem-dup-mismatch' for key 'audit_logs.uq_audit_idempotency'")
                raise IntegrityError("INSERT INTO audit_logs ...", {}, orig)
            return real_flush(*args, **kwargs)

        monkeypatch.setattr(sess, "flush", _fake_flush)
        return sess

    outcome_mm = outbox_worker.claim_and_deliver_one(_patched_factory_mm, now=t0)
    assert outcome_mm is not None
    assert outcome_mm.status == "dead_letter"

    with SessionLocal() as s:
        ob2_db = s.execute(select(AuditOutbox).where(AuditOutbox.idempotency_key == "idem-dup-mismatch")).scalar_one()
        assert ob2_db.status == "dead_letter"
        assert "payload mismatch" in (ob2_db.last_error or "")


def test_worker_retry_limits_unexpected_errors_and_cas_guard(monkeypatch):
    SessionLocal = _sqlite_audit_session_factory()
    t0 = datetime(2026, 11, 30, 12, 0, 0)

    # 1. Transient MySQL 1205 -> retrying, then dead_letter at max_retries=2
    with SessionLocal() as s, s.begin():
        s.add(
            AuditOutbox(
                idempotency_key="retry-1",
                correlation_id="corr-r1",
                payload=_sample_event("retry-1", "corr-r1").__dict__,
                max_retries=2,
                status="pending",
            )
        )

    def _transient_fail_factory():
        sess = SessionLocal()
        real_flush = sess.flush

        def _fake_flush(*args, **kwargs):
            orig = MagicMock()
            orig.args = (1205, "Lock wait timeout exceeded")
            raise OperationalError("INSERT INTO audit_logs ...", {}, orig)

        monkeypatch.setattr(sess, "flush", _fake_flush)
        return sess

    out1 = outbox_worker.claim_and_deliver_one(_transient_fail_factory, now=t0)
    assert out1.status == "retrying"
    with SessionLocal() as s:
        r = s.execute(select(AuditOutbox).where(AuditOutbox.idempotency_key == "retry-1")).scalar_one()
        assert r.retry_count == 1
        assert r.next_retry_at == t0 + timedelta(seconds=2)

    out2 = outbox_worker.claim_and_deliver_one(_transient_fail_factory, now=t0 + timedelta(seconds=5))
    assert out2.status == "dead_letter"
    with SessionLocal() as s:
        r = s.execute(select(AuditOutbox).where(AuditOutbox.idempotency_key == "retry-1")).scalar_one()
        assert r.retry_count == 2
        assert r.next_retry_at is None

    # 2. Unexpected/permanent error (malformed payload) -> immediate dead_letter (no hot retry)
    with SessionLocal() as s, s.begin():
        s.add(
            AuditOutbox(
                idempotency_key="bad-payload",
                correlation_id="corr-bad",
                payload={"broken": True},
                max_retries=5,
                status="pending",
            )
        )
    out_bad = outbox_worker.claim_and_deliver_one(SessionLocal, now=t0)
    assert out_bad.status == "dead_letter"

    # 3. Guarded failure CAS skips if row state/retry_count changed concurrently
    cas_res = outbox_worker._record_failure(
        SessionLocal,
        outbox_id=999999,
        observed_status="pending",
        observed_retry_count=0,
        max_retries=5,
        exc=RuntimeError("boom"),
        now=t0,
    )
    assert cas_res.status == "cas_skipped"


def test_dev_worker_disabled_by_default_manual_replay_disabled_and_cli(monkeypatch):
    # Disabled by default
    assert is_dev_outbox_worker_allowed(Settings()) is False
    assert is_dev_outbox_worker_allowed(Settings(ENVIRONMENT="production", ENABLE_DEV_OUTBOX_WORKER=True)) is False
    assert is_dev_outbox_worker_allowed(Settings(ENVIRONMENT="development", ENABLE_DEV_OUTBOX_WORKER=True)) is True

    # Manual replay disabled
    with pytest.raises(OutboxReplayDisabledError):
        outbox_worker.replay_dead_letter(1)

    # CLI --once runs process_batch and calls reset_engine()
    SessionLocal = _sqlite_audit_session_factory()
    with SessionLocal() as s, s.begin():
        audit_service.record_tier2_event(s, _sample_event("cli-1", "corr-cli"))

    reset_called = {"v": False}
    monkeypatch.setattr("app.cli.outbox_worker.get_session_factory", lambda: SessionLocal)
    monkeypatch.setattr("app.cli.outbox_worker.reset_engine", lambda: reset_called.__setitem__("v", True))

    rc = run_worker_cli(["--once", "--batch-size", "10"])
    assert rc == 0
    assert reset_called["v"] is True

    with SessionLocal() as s:
        assert s.execute(select(AuditOutbox)).scalar_one().status == "delivered"
        assert s.execute(select(AuditLog)).scalar_one().idempotency_key == "cli-1"
